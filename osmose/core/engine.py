################################################################################
# engine.py — commands in, events out. The only object the Qt layer constructs.
#
# Everything below this file decides one thing well and knows nothing about the
# others: the collector names bursts, the conversation rules on them, the driver
# guards the wire, the scheduler owns the clock, the store owns what survives a
# restart. This is where they are wired together, and the wiring IS the policy —
# which is why the order of things in `recall()` and `tick()` is written down
# here rather than being whatever fell out.
#
# It replaces v1's `ui/midi_link.py`, minus Qt: five QTimers become one `tick`,
# fourteen flags become one `Conversation`, and a 180-line `_apply_dump` becomes
# a `Decision` acted on.
#
# ─── NOTHING HERE READS A CLOCK ──────────────────────────────────────────────
#
# `now` arrives as an argument to `tick()` and `pulse()` and is passed to
# everything that needs it. A command from the surface — a tap on a preset — has
# no `now` of its own, so it uses the instant of the last tick: at most 16 ms
# old, on a path whose shortest promise is 3 seconds. That is the ONLY piece of
# remembered time in the package, and it is remembered rather than read.
#
# ─── THREE THINGS THIS FILE OWNS THAT NOTHING BELOW IT CAN ───────────────────
#
# 1. THE RECALL GATE IS OPENED HERE. `driver.open_gate()` is called on any
#    finished collection, because whatever the device was reporting, it has
#    finished talking and the preset change is over. v1 does this from inside
#    `_finish_collection`; a Qt-free, clock-free collector cannot, and a driver
#    that knew what a dump was would be a driver that knew the protocol.
#
# 2. AN UNANSWERED COLLECTION IS ABANDONED HERE. A solicited capture the device
#    never answers wedges the collector — every later `request_dump` is refused
#    — and the wire layer cannot tell "no answer yet" from "no answer coming".
#    That is the backstop's job, and the backstop is a Task in this file.
#
# 3. `recall()`'s ORDER IS POLICY. Horizon, seed, one Stale, send, arm. See
#    `recall` for why each step is where it is; every one of them was a bug.
################################################################################

import os
from copy import deepcopy
from dataclasses import replace
from pathlib import Path

from ..log import logger
from ..params.loader import ParamMap
from ..store.presets import PresetDatabase
from ..wire import haken, matrix_names
from ..wire.collector import CaptureInfo, Collector
from ..wire.dump import (
    FORMULA_CONFIG_IDS,
    FORMULA_MACRO_AXES,
    Cell,
    Dump,
    formula_config,
    formula_macros,
)
from ..wire.router import Router
from ..wire.transport import from_wire
from . import config_fields, patch_points
from .canary import ReadCanary
from .clock import PPQN, Clock
from .conversation import Conversation, ExpiryAction, Facet
from .driver import HAKEN, KEYS, Driver
from .events import (
    STALE_FACETS,
    ClockState,
    ConfigWrite,
    DeviceIdentity,
    DeviceStatus,
    DspLoad,
    EngineSnapshot,
    EventBus,
    FormulaRead,
    FormulaWrite,
    Homes,
    KeyboardState,
    LabelsChanged,
    LibraryChanged,
    LooperState,
    PatchDetail,
    PatchWrite,
    PresetIdentity,
    Ribbon,
    ScanProgress,
    SettingApply,
    SliderMacro,
    Stale,
    StashChanged,
    SyncExpired,
    SyncState,
    ValuesChanged,
)
from .keyboard import Keyboard
from .looper import ChannelPool, Player, Recorder, note_onsets, strip_forbidden
from .modes import Mode
from .observations import observation_from_dump
from .scanner import Scanner, slots_for
from .scheduler import Scheduler, Task
from .setting_apply import ABORTED, DONE, Applier, same_name
from .setting_state import SettingState
from .stash import Stash
from .state import (
    Reading,
    dump_from_snapshot,
    labels_from_dump,
    macro_driven_by_pedal2,
    matrix_facets,
    parse_author,
    parse_tags,
    patch_from_dump,
    reconcile,
    values_from_dump,
)
from .timing import (
    FORMULA_PATIENCE_S,
    HOTPLUG_PERIOD_S,
    IDLE_DUMP_PERIOD_S,
    IDLE_POLL_AFTER_S,
    IDLE_SWEEP_PERIOD_S,
    PATCH_READBACK_S,
    RECALL_SILENCE_S,
    RING_DUMP_COOLDOWN_S,
    STORM_REPORT_S,
    TICK_S,
)

log = logger("midi")
scan_log = logger("scan")

#: While this exists, something else is driving the Osmose (the standalone
#: preset scanner) and this app must keep its hands off. Two clients
#: interleaving configToMidi requests would corrupt both captures.
SCAN_LOCK = Path.home() / ".osmose-scan.lock"

#: "Every tick", as a period. NOT `TICK_S` itself: Qt's default coarse timer may
#: fire up to 5% early, and a period of exactly one tick would then occasionally
#: find itself not yet due and double the flush latency for that frame. Half a
#: tick is a period the tick cannot outrun in either direction.
EVERY_TICK_S = TICK_S / 2

#: The parameter the connect canary prefers to test the read convention on.
#: EQ tilt: documented by Expressive E, 64 = flat, a tone change rather than a
#: level jump if the "no-op" turns out to write, and the very control
#: `probe_relative.py` chose for the same reasons. Any CC-addressable parameter
#: the dump mentions will do; this one is simply the least alarming to be wrong
#: about, and the engine falls back to whatever the dump does mention.
CANARY_PARAM = "eq_tilt"

#: How many ring dumps one session may write of its own accord.
#:
#: A COUNT AND NOT A TIME, which is why it is here rather than in `timing.py`.
#: `RING_DUMP_COOLDOWN_S` bounds how OFTEN; this bounds how many at all, so a
#: panel left running for a fortnight beside a sick instrument cannot write one
#: every two minutes for a fortnight. `dump_ring` asked for by hand is not
#: counted against it — a person asking is not the failure mode this defends.
RING_DUMPS_PER_SESSION = 6


class Engine:
    """The whole of the instrument-facing application, with no Qt in it."""

    def __init__(self, param_map: ParamMap, router: Router,
                 store: PresetDatabase | None = None,
                 scheduler: Scheduler | None = None,
                 clock: Clock | None = None,
                 ring=None) -> None:
        self._map = param_map
        self._router = router
        # ── THE MIDI RING ────────────────────────────────────────────────
        # Filled by the transports, which is a layer down and out of this
        # file's way; owned HERE because this is the only object that knows
        # when something has gone wrong enough to be worth writing out. See
        # `_alarm` for the argument about doing that automatically.
        self._ring = ring
        self._ring_dumps = 0
        self._ring_dumped_at: float | None = None
        self._store = store if store is not None else PresetDatabase.load()
        self._scheduler = scheduler if scheduler is not None else Scheduler()
        self.clock = clock if clock is not None else Clock()

        self.events = EventBus()
        self._collector = Collector()
        self._driver = Driver(router)
        self._conversation = Conversation()
        # What is under the hands. Read-only in every sense: it decodes a
        # stream nobody asked for and nothing it holds is ever transmitted.
        self._keyboard = Keyboard()
        # ── THE LOOPER (§3's first rung, §4's stacking) ──────────────────────
        # `docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md`. RAM
        # only: `_takes` holds every recording made this session,
        # `_selected_take` is which of them the transport is showing/arming
        # (touched by select AND by toggle — "the most recently touched one",
        # never necessarily "the one playing" now that more than one can be),
        # and the recorder is the same object for the session's whole life —
        # matching `self._keyboard` and `self._driver` above.
        self._recorder = Recorder()
        self._takes: list = []
        self._selected_take: int | None = None
        # ONE SHARED POOL FOR THE WHOLE SESSION (§4). Every `Player` this
        # engine builds is handed THIS instance, never one of its own, so a
        # note-on on one take can see what a note-on on another — or a live
        # hand's `Voice.channel` — already holds. `Player()` built with no
        # pool (every direct call in `tests/test_looper.py`) is a different,
        # PRIVATE object, and that difference is exactly what keeps a solo
        # take's playback byte-for-byte unaffected by stacking's existence —
        # see `looper.py`'s own header.
        self._channel_pool = ChannelPool()
        # index -> its own `Player`, ONLY while playing — an index leaves
        # this dict the instant its `Player` stops, whether by finishing
        # naturally, by `looper_stop()`, by a toggle-off, or by a new
        # recording starting. `_pump_looper` is the only place a finished
        # `Player` is pruned from it.
        self._players: dict[int, Player] = {}

        # The one piece of remembered time in the package. See the header.
        self._now = 0.0
        self._last_touch: float | None = None

        # What the surface is currently showing, so that an event can report a
        # CHANGE rather than a state. A prediction the device then confirms then
        # costs one movement of the knobs and not two, which is the entire
        # payoff of keeping each preset's dump.
        self._values: dict = {}
        #: What each preset-scoped control held as the loaded preset LOADED,
        #: and whether the next clean dump may still say so — see `_note_homes`.
        self._homes: dict[str, int] = {}
        self._homes_armed = True
        self._labels: dict[str, str] = {}
        self._name = ""
        self._author = ""
        self._tags: tuple[str, ...] = ()
        self._slider_macro: int | None = None
        self._ribbon: dict = {}
        #: WIP patches, RAM only, spanning presets. `core/stash.py`.
        self._stash = Stash()
        self._patch: dict = {}
        #: The last-built patch's RAW stream-20 block, int-keyed — what
        #: `write_config_field` folds an unconfirmed poke into so the CONFIG
        #: band and its editor redraw without waiting for a re-read the
        #: instrument never volunteers. Set beside `_patch` in
        #: `_build_patch`, from the same dump.
        self._matrix_config: dict[int, int] = {}
        # (row, col) -> the WHOLE CELL we last sent for that patch point. An
        # EXPECTATION and never a reading: nothing here is written into
        # `_ribbon`, so the BADGE goes on showing what the device last SAID
        # until it says otherwise — the ribbon is a claim about the stored
        # preset and an unconfirmed edit is not one.
        #
        # IT WAS A BARE `bool` UNTIL 2026-08-03, when the mute stopped being
        # the only thing writable. A verify that compared mutes alone would
        # have passed a value write that landed on the wrong cell, silently:
        # the mute of the cell we aimed at is unchanged either way. The whole
        # cell is what `probe_matrix_write.py` diffs and it is what this diffs.
        self._patch_expect: dict[tuple[int, int], patch_points.CellIntent] = {}
        self._verifying = False
        # ── THE FORMULA READOUT ──────────────────────────────────────────
        # Which formula a read is outstanding for, and the last block that
        # came back. `_formula` carries the SELECTOR it describes — see
        # `events.FormulaRead` — because "the last block" and "the block for
        # the cell on screen" are different things that look identical.
        # Both are dropped whole on a preset change: the cursor does not
        # survive a recall (measured 2026-08-04) and a cell's letter names a
        # different formula in the next sound anyway.
        self._formula_wanted: int | None = None
        self._formula = FormulaRead()
        # Whether any stream-19 poke has been sent since the last recall or
        # preset change — the FORMULAS editor's writes. It is what makes a
        # recall of the SAME preset drop the held block: the recall restores
        # the formula and clears the cursor, so a block carrying our edits
        # would be describing a state the instrument no longer holds.
        self._formula_written = False
        # ...and WHICH pokes those were: selector -> {poke id -> value}, the
        # stream-19 writes this session has sent since the last recall or
        # preset change. A saved setting has to say what was edited, and the
        # instrument cannot be asked — the formula cursor is write-only here
        # and a recall is the only undo. `_formula_written` is only the
        # boolean "is the held block untrue"; this is the record. Cleared in
        # exactly the two places that flag is: `recall()` and the preset-name
        # change in `_publish_identity` (a front-panel change has no recall).
        self._formula_edits: dict[int, dict[int, int]] = {}
        # The name the last CONFIGURATION described — set wherever the ribbon
        # is applied from a dump, so it moves ~1.4 s AFTER `_name` on any
        # preset change. `save_setting` refuses while the two disagree: a
        # change made on the instrument's own front panel never passes
        # `recall()`, so the gate stays open and nothing is marked stale, and
        # in that gap everything on hand is still the LAST preset's.
        self._configured_name = ""
        # The saved setting being put back, if one is — `core/setting_apply.py`.
        # Kept once finished, so what it last said can still be asked.
        self._applier: Applier | None = None
        self._stale = {facet: False for facet in STALE_FACETS}
        self._reading = False
        self._connected = False
        self._port_name = ""
        self._clock_state = ClockState(bpm=self.clock.bpm, running=False, beat=0)
        self._looper_state = LooperState()
        self._scan_state = ScanProgress()

        self._browsing = False
        self._last_dump: Dump | None = None
        # ── WHAT THE INSTRUMENT SAID IT IS ───────────────────────────────
        # `"firmware 10.52, Osmose"`, once the device has volunteered it. Empty
        # until then, and empty is the NORMAL state for the first second and a
        # half of a session: the Osmose answers no discovery request — not
        # Haken's handshake and not MIDI's own Identity Request — so this
        # cannot be asked for. It arrives with the first CONFIG dump; an
        # announcement burst carries none.
        #
        # Cleared on a replug, with the canary and for the same reason: a
        # reconnect may be a different unit or the same one on new firmware,
        # and a connection is the granularity at which the answer can change.
        self._identity = ""
        # ── ...AND WHAT ITS DSPS ARE CARRYING ────────────────────────────
        # dsp# -> load in 4% units, the `cc_txUsg_rxDis` trio off the last
        # dump that stated it. STICKY LIKE `_identity` and for a stronger
        # reason: the trio arrives ONLY in the preamble answering a recall we
        # sent — measured, no front-panel change and no idle-poll answer
        # carries it — so most dumps say nothing about it and a per-dump copy
        # would blank on every one of them. Cleared on a replug with the
        # identity: a reading about an instrument nobody has heard from is
        # not a reading.
        self._dsp_usage: dict[int, int] = {}
        # What the bus has been told, so publication is a COMPARISON rather
        # than a flag two writers would have to keep in step: the wire path
        # (`_on_message`) and the dump path (`_note_dsp_usage`) both mutate
        # `_dsp_usage`, and `_publish_dsp_usage` — called on the tick, never
        # from inside a MIDI read — says it once when it moved.
        self._dsp_usage_published: dict[int, int] = {}
        self._pulses_sent = 0
        self._beats = 0

        # ── The cheap tier of the idle poll ──────────────────────────────
        # Every parameter with a channel-1 form, which is what a channel-2
        # no-op can ask about. The ten stream-20 pokes are not here and cannot
        # be: they have no channel-1 form, so a dump remains the only way to
        # learn one. Ordered as the map declares them, so a sweep walks the
        # surface in the order somebody reading the YAML would expect.
        self._readable = tuple(p for p in param_map.params
                               if p.midi.kind == "cc" and p.midi.cc is not None)
        self._sweep_queue: list = []
        self._sweep_due = float("-inf")
        self._sweep_sent = 0
        self._sweep_answered = 0
        # Echoes admitted inside `router.poll()`, drained by `_inbound`. NOTHING
        # IS PUBLISHED FROM THE WIRE — the collector goes to some trouble to
        # ensure a caller can never be re-entered from inside a MIDI read, and a
        # ValuesChanged emitted from a listener would undo that for one event.
        self._echoes: list[tuple[str, int]] = []
        # IS THE NO-OP STILL A NO-OP? Re-armed on every connect. Reads are off
        # until it says otherwise — see canary.py.
        self._canary = ReadCanary()

        # The panel's own scan. `_scan_capture` is which collection the scanner
        # asked for, so that the announcement the device volunteers on every one
        # of its recalls cannot be mistaken for the answer — v1 tells them apart
        # by which callback happened to be registered when the burst opened.
        self._scanner: Scanner | None = None
        self._scan_capture: int | None = None
        self._scan_callback = None
        self._scan_shown = -1

        router.subscribe(self._on_message)
        router.open_all()
        self._register_tasks()

    # ── The two things the shell drives ──────────────────────────────────

    def tick(self, now: float) -> None:
        """One frame. Everything in this system happens inside one of these."""
        if self._last_touch is None:
            # Started, and nobody has touched anything yet. Recorded rather than
            # left at zero, which would read as "idle since 1970" and fire the
            # background poll on the first frame.
            self._last_touch = now
        self._now = now
        self._scheduler.tick(now, self._conversation.mode)

    def pulse(self, now: float) -> None:
        """The clock master's own cadence. 2 ms, and separate for a reason.

        24 PPQN at 240 BPM is a pulse every 10 ms, which the 16 ms tick cannot
        deliver at all — AND BECAUSE IT IS SEPARATE, NOTHING GATING THE TICK
        APPLIES TO IT. That is how v1 came to push 48 messages a second straight
        through every recall, and a scan is 640 recalls back to back: the one
        thing this instrument does not survive.

        The missed pulses are DROPPED and `pulses_due` is not even called, so
        nothing accumulates to be fired off in a burst afterwards. A clock that
        catches up by sending forty pulses at once is worse than one that missed
        them; the gate is under a second and the arp resumes a fraction of a
        beat out.
        """
        self._now = now
        if self._driver.recall_gate.closed or self._conversation.mode is Mode.SCANNING:
            return
        due = self.clock.pulses_due(now)
        if not due:
            return
        sent = self._driver.send([haken.realtime("clock")] * due)
        self._pulses_sent += sent
        # PROOF THAT PULSES ARE REALLY LEAVING, once a bar rather than 24 times
        # a beat. `router.send` returns 0 when there is no open transport, so a
        # count that stays at zero says the clock is running and nothing is
        # going anywhere — a different fault from the Osmose ignoring a train it
        # is receiving, and the two were indistinguishable before.
        if self._pulses_sent and self._pulses_sent % (PPQN * 4) < due:
            log.debug("clock: %d pulses sent at %.1f BPM",
                      self._pulses_sent, self.clock.bpm)
        self._beats += due
        if self._beats >= PPQN:               # once a quarter note, for the dot
            self._beats -= PPQN
            self._publish_clock(beat=self._clock_state.beat + 1)

    def close(self) -> None:
        """Shut down. Never leave the scan lock behind: a stale one silently
        disables the idle poll for every future run."""
        if self._scanner is not None:
            SCAN_LOCK.unlink(missing_ok=True)
        self._router.close_all()

    # ── The task table (spec §6.2) ───────────────────────────────────────

    def _register_tasks(self) -> None:
        """Registration order IS the order within a tick. See scheduler.py.

        Outbound before inbound, exactly as v1's `_on_flush` has it; the scan
        pump after the inbound, so a dump that arrived on this very tick reaches
        the scanner before it is asked whether it timed out; and the three
        deadlines last, because a backstop is the last resort and everything
        that could still legitimately answer must run before anything gives up.

        `idle-poll` IS REGISTERED BEFORE `cc-sweep`, and the design's table has
        them the other way round. It matters on exactly one tick — the one where
        both tiers come due, which is every twelfth sweep at the periods below.
        Registration order is order within a tick, so with the sweep first the
        read leaves, the poll then opens its capture, and the echo arrives ~2 ms
        later INSIDE that capture: appended to somebody else's dump, decoded
        into its `ch1_cc`, and discarded with it if it turns out to be a
        leftover. The reply is lost and nothing says so. With the poll first, it
        opens the capture and the sweep's own `when` predicate — which requires
        `not collecting` — is then false, so the read is simply not sent. Rule
        enforced by ordering rather than by a second guard.
        """
        add = self._scheduler.add
        both = frozenset({Mode.NORMAL, Mode.SCANNING})

        add(Task("flush", self._flush, period_s=EVERY_TICK_S))
        # OUTBOUND, LIKE FLUSH, AND RIGHT BESIDE IT. Default modes (NORMAL
        # only) is the whole of "a scan owns the instrument" for this task —
        # nothing else has to remember to exclude SCANNING. `_pump_looper`
        # asks `Driver.silent` itself for the recall-gate/outbound-hold half;
        # this is the mode half, the same split `pulse()`'s two checks make.
        add(Task("looper-play", self._pump_looper, period_s=EVERY_TICK_S))
        # A SAVED SETTING'S APPLIER, OUTBOUND LIKE THE TWO ABOVE AND AHEAD OF
        # `inbound` ON PURPOSE. The dump that starts it is heard in `inbound`,
        # and its first step is DEFERRED behind that dump's patch build (see
        # `_apply_dump`) — so registered here it cannot run a phase on the
        # very tick the dump arrived, ahead of the build. NORMAL only: a scan
        # owns the instrument, and `begin_scan` aborts it anyway.
        add(Task("setting-apply", self._pump_setting, period_s=EVERY_TICK_S))
        add(Task("inbound", self._inbound, period_s=EVERY_TICK_S, modes=both))
        add(Task("scan-pump", self._pump_scan, period_s=EVERY_TICK_S,
                 modes=frozenset({Mode.SCANNING})))
        add(Task("hotplug", self._hotplug, period_s=HOTPLUG_PERIOD_S, modes=both))
        add(Task("idle-poll", self._idle_poll, period_s=IDLE_DUMP_PERIOD_S,
                 when=self._may_poll))
        # EVERY TICK, not every IDLE_SWEEP_PERIOD_S. The period is the cadence
        # at which a sweep STARTS; the task itself runs on every eligible frame
        # and emits at most one read, so 25 reads spread over ~400 ms. The
        # pacing is free at this tick rate and it means a recall or a touch
        # landing mid-sweep stops the rest of it rather than racing 50 messages
        # already on the wire — the predicate is re-evaluated per tick, and
        # reads that never went out need no cancelling.
        add(Task("cc-sweep", self._sweep, period_s=EVERY_TICK_S,
                 when=self._may_sweep))
        add(Task("storm-report", self._report_storm, period_s=STORM_REPORT_S))
        add(Task("sync-backstop", self._sync_expired))
        add(Task("read-backstop", self._reads_expired))
        add(Task("recall-gate-backstop", self._gate_expired, modes=both))
        # AMONG THE DEADLINES AND ASKING FOR NOTHING, which is why it can sit
        # ahead of `patch-readback` without taking the "last of them" place
        # that comment claims. It only gives up: a formula read whose dump
        # never carried the block says so and stops, and no message leaves.
        add(Task("formula-backstop", self._formula_expired))
        # AMONG THE DEADLINES, AND LAST OF THEM. It asks for a ~605-message
        # configuration, so everything that could make that unnecessary or
        # unsafe must have run first — `inbound` may have delivered the dump
        # that answers it on this very tick, and `recall-gate-backstop` may be
        # about to reopen the gate it would otherwise defer on. NORMAL only,
        # like the poll: a scan owns the instrument and issues 640 recalls, and
        # the expectation is dropped by the first of them anyway.
        add(Task("patch-readback", self._patch_readback_due))

    # ── The wire ─────────────────────────────────────────────────────────

    def _on_message(self, message, key: str) -> None:
        """One message in, from `router.poll()`. Only the Haken port is read.

        ...EXCEPT BY THE KEYBOARD, which hears every port — and hears the
        KEYS port DIFFERENTLY, as of the velocity work. The play port is the
        keybed's own output and describes the SAME keypress the Haken port
        does, on a channel it allocates independently, so feeding it into the
        voice decode would draw every note twice: it goes to
        `Keyboard.strike`, the velocity donor, instead. Everything else — the
        Haken port, a DIN transport — is fed whole, and within `feed` the
        message TYPE still decides everything, which is the rule
        `backend_usb.is_performance` follows one layer down. The engine is
        the right place for this split because the transport key is the one
        fact the bytes cannot carry: the two ports emit identical note-ons.

        The keyboard is asked FIRST, before the echo test and before the
        collector, so that a decoder on the hot path is never downstream of
        anything that might return early. It publishes nothing — see
        `_inbound`.

        NOTHING HERE FILTERS BY MESSAGE TYPE, AND THAT IS THE DESIGN. Since
        2026-08-03 the ports ignore nothing, so a sysex, a clock or an active
        sense reaches this method — and each of the three consumers below
        states its own acceptance rather than relying on this one to have
        pre-screened them: `Keyboard.feed` and `Keyboard.strike` name the
        types they decode, the echo test asks `type == "control_change"`
        before it reads a channel, and `Collector.feed` takes channel messages
        only. The engine is the wrong place for the rule because the three
        rules are different; what it must not do is quietly narrow the wire
        for all of them.
        """
        if key == KEYS:
            self._keyboard.strike(message, self._now)
        else:
            self._keyboard.feed(message, self._now)
            # THE LOOPER'S RECORDER, MIRRORING THE KEYBOARD CALL ABOVE. Fed
            # from every non-KEYS port for the same reason `Keyboard.feed`
            # is — a DIN transport is a legitimate performance source too —
            # and it is a plain append while `recording`, same cost shape as
            # `Keyboard.feed`: cheap when idle, one list append while it runs.
            if self._recorder.recording:
                self._recorder.feed(message, self._now)
        if key != HAKEN:
            return
        # IS THIS THE ANSWER TO A READ? Asked BEFORE the message is fed to the
        # collector, so that `collecting` unambiguously means "a burst was
        # already open when this arrived" — an echo that lands inside a capture
        # belongs to the dump, not to us. (A channel-1 CC never opens a capture,
        # only a channel-16 ccStream does, so the two orderings agree today;
        # asking first is what keeps them agreeing.)
        if (message.type == "control_change"
                and message.channel == haken.CH_CONTROL):
            answered = self._conversation.admit_echo(
                message.control, self._collector.collecting)
            if answered is not None:
                self._echoes.append((answered, message.value))
        # THE DSP LOAD IS READ OFF THE WIRE, BECAUSE NO COLLECTION CAN HOLD
        # IT. The `cc_txUsg_rxDis` trio rides in the preamble answering a
        # recall — BEFORE the announcement's first `ccStream` — and a recall
        # opens no capture, so a volunteered collection opens two messages
        # too late and the trio is heard and never kept: the identity-CC
        # mechanism exactly, except that no solicited capture rescues this
        # one (idle-poll answers carry no trio, measured). So the engine
        # reads the three CCs as they pass. State only — the publication
        # rides the tick (`_inbound`), never a MIDI read.
        if (message.type == "control_change"
                and message.channel == haken.CH_CONFIG
                and message.control == int(haken.CC.TX_USAGE)):
            self._dsp_usage[message.value >> 5] = message.value & 0x1F
        self._collector.feed(message, self._now)
        if haken.is_heartbeat(message):
            # THE ONLY UNPROMPTED TRAFFIC THIS INSTRUMENT PRODUCES, ~10.05 s
            # apart. Informational: `Device.seen` on the surface is PORT
            # PRESENCE and always has been, so nothing gates on this — it is
            # kept because "has the instrument said anything of its own accord"
            # is a different question from "is the port open", and the log line
            # that answers it is the one worth having when a panel looks alive
            # and the instrument is not.
            self._driver.heartbeat_seen = True

    def _flush(self, now: float) -> None:
        """Put queued parameter changes on the wire. NORMAL only.

        A scan is a sequence of preset recalls, so the queue is HELD for the
        whole of one — coalesced values, newest wins, and they go out intact the
        moment it finishes. That is a column in the task table rather than an
        `if scanning` here, which is the point of having modes at all.
        """
        self._driver.tick(now, collecting=self._collector.collecting)

    def _inbound(self, now: float) -> None:
        """Drain the ports, and harvest at most one finished dump."""
        self._router.poll()
        # THE KEYBOARD, ONCE PER TICK AND ONLY WHEN IT MOVED. `_on_message` fed
        # the decoder from inside `router.poll()`; publishing there would emit
        # ~100 events a second while somebody plays, synchronously, into the
        # panel's own event loop — and it would be a publication from inside a
        # MIDI read, which is precisely what the collector goes to trouble to
        # make impossible. So the wire updates state and the TICK announces it.
        if self._keyboard.take_change():
            self.events.publish(KeyboardState(voices=self._keyboard.voices(),
                                              at=self._now))
        # The keyboard's pattern, one line down: `_on_message` updated the
        # load as the trio passed, and the tick announces it — once, whole,
        # after all three messages of a trio that arrived this frame.
        self._publish_dsp_usage()
        self._answer_reads()
        harvested = self._collector.tick(now)
        if harvested is None:
            return
        dump, capture = harvested

        # THE GATE OPENS HERE, AND ONLY HERE. Whatever the device was
        # reporting, it has finished talking, so the preset change is over and
        # the surface may speak again. Unconditional, and before anything is
        # decided about the dump: a dump that turns out to be a leftover still
        # proves the instrument is answering.
        self._driver.open_gate()
        self._scheduler.disarm("recall-gate-backstop")

        if self._scanner is not None and capture.id == self._scan_capture:
            # The scanner's own answer, told apart from the announcement the
            # device volunteers on every one of its 640 recalls BY CAPTURE ID —
            # where v1 can only tell them apart by which callback happened to be
            # registered when the burst opened. `Scanner._receive` only stores
            # it; `pump` does the recording, so nothing happens re-entrantly
            # from inside the wire.
            self._scan_capture = None
            callback, self._scan_callback = self._scan_callback, None
            if callback is not None:
                callback(dump)
            return

        self._apply_dump(dump, capture, now)

    # ── Asking ───────────────────────────────────────────────────────────

    def _ask(self, now: float) -> int:
        """Ask the device for a dump if we may, and return the wait's HORIZON.

        The horizon is the id of the last capture that CANNOT be the answer, and
        all three branches below compute it rather than one of them being the
        real case and the others exceptions.

        READ IT BEFORE THE QUESTION GOES OUT. `request_dump` opens the answering
        capture synchronously and returns its id, so a horizon read afterwards
        is the answer's own id and the comparison throws away the very dump that
        was asked for — hence `opened - 1`, which is the collector's own
        prescription.
        """
        if self._collector.collecting:
            # A REFUSAL IS NOT "NOTHING IS COMING". A dump is already arriving
            # and it is the one this call wanted, so the capture that is open
            # answers it — the horizon is the one before it. v1 returns False
            # from `request_state` here and keeps the indicator lit for exactly
            # this reason.
            return self._collector.current_capture_id - 1
        if self._driver.recall_gate.closed:
            # A preset change is underway. Nothing may be transmitted, and
            # nothing needs to be: the device announces the load itself, so a
            # dump is coming for that reason instead. It has not opened yet, so
            # the horizon is the last capture there was.
            return self._collector.current_capture_id
        opened = self._collector.request_dump(now)
        self._driver.request_dump()
        return opened - 1

    def resync(self) -> None:
        """Read the device's current state into the surface, at the user's
        request.

        Without this the surface opens showing its own defaults, which are
        almost never what the Osmose holds — every control reads as a value the
        device does not have, and touching one sends that wrong value.

        No `expect`: a resync asks about whatever is loaded, so there is no name
        to check the answer against, unlike a recall which knows what it asked
        for.
        """
        now = self._now
        if not self._driver.connected:
            # The ONE refusal that really does mean nothing is coming, and
            # nothing will. Anything outstanding is unanswerable too.
            self._conversation.device_lost()
            self._scheduler.disarm("sync-backstop")
            self._publish_reading()
            return
        horizon = self._ask(now)
        self._conversation.resync_sent(foreground=True, horizon=horizon, now=now)
        self._arm_sync_backstop()
        self._publish_reading()

    def _may_poll(self) -> bool:
        """Whether a background re-read is allowed right now.

        SHARED BY BOTH TIERS — `_may_sweep` is this plus one capability check —
        because every clause below applies to a two-message read exactly as it
        does to a ~605-message dump. Sharing the predicate is what keeps two
        mechanisms one policy.

        ONLY A PRESET LOAD TRIGGERS A DUMP. Front-panel edits to the FX dials,
        the EQ and the rest are not announced — measured, not assumed — so
        following them needs polling, and a dump is ~620 messages, so it only
        happens once the panel has been left alone.

        BROWSING IS NOT IDLE. Reading a list of 670 presets touches nothing, so
        a timer alone counts it as an empty room and asks the device for its
        state — and a dump takes ~1.4 s, so it is regularly still on the wire
        when the recall finally goes out. Not asking while somebody is choosing
        prevents the collision instead of tidying up after it.
        """
        if not self._driver.connected or self._collector.collecting:
            return False
        if self._browsing or SCAN_LOCK.exists():
            return False
        # ...AND NEVER WHILE THE OUTBOUND HOLD IS ON. The request would be
        # refused at `Driver.request_dump` anyway, so this is not about
        # traffic — it is about not OPENING a collection that nothing can
        # fill. `_ask` opens the capture before the request leaves (it has to;
        # the answer starts arriving immediately), so a poll during a hold
        # would arm the sync backstop against a dump that was never asked for
        # and report a timeout every period.
        if self._driver.outbound_hold.held:
            return False
        # A BACKGROUND POLL NEVER DISPLACES AN OUTSTANDING WAIT (§4.7). The
        # conversation says so too and logs if it ever happens; the predicate is
        # where it is prevented.
        if self._conversation.wait is not None:
            return False
        return self._idle_for(self._now) >= IDLE_POLL_AFTER_S

    def _idle_poll(self, now: float) -> None:
        """The expensive tier. Background: no reading indicator for something
        nobody asked for."""
        horizon = self._ask(now)
        self._conversation.resync_sent(foreground=False, horizon=horizon, now=now)
        self._arm_sync_backstop()

    # ── The cheap tier: 25 values, two messages each ─────────────────────

    def _may_sweep(self) -> bool:
        """Whether a cheap value read is allowed right now.

        THE SAME PREDICATE AS THE DUMP TIER, and that is the point: every clause
        of `_may_poll` applies to a read as much as to a dump, and sharing it is
        what keeps two mechanisms one policy. `not collecting` is the sharp one
        — a read sent into an open collection puts a channel-1 CC inside
        somebody else's dump, where it resets the collector's quiet timer and
        joins a burst whose message count is a diagnostic the log prints.

        The one thing added is not a policy but a capability: until the connect
        canary has proved that a channel-2 no-op really is a no-op on this
        instrument, there is no read to allow. See canary.py.
        """
        return self._may_poll() and not self._canary.failed

    def _sweep(self, now: float) -> None:
        """One read per tick, twenty-five per period.

        The canary comes first and holds the sweep back until it has settled:
        reads FAIL CLOSED, so nothing ordinary goes out until the convention has
        been checked against this connection.
        """
        if not self._canary.passed:
            self._check_the_convention(now)
            return

        if not self._sweep_queue:
            if now < self._sweep_due:
                return
            # DROP THE LAST SWEEP'S UNANSWERED READS BEFORE ASKING AGAIN. The
            # backstop would do it, but backstops run LAST within a tick — that
            # is the rule that lets a dump arriving on this very frame be
            # applied before the wait for it is abandoned — so on the tick a new
            # sweep starts the previous sweep's entries are still in the table
            # and the first parameter's read is refused as a duplicate of one
            # that is already ten seconds stale. It cost the head of the sweep,
            # once per period, silently. This is not a second schedule: nothing
            # here decides a deadline, it runs the same expiry a moment earlier
            # because the sweep is about to need the table.
            self._reads_expired(now)
            # ...and the cadence is measured from HERE, never from the due time
            # that was missed. A periodic never pays back a debt: three sweeps
            # fired back to back would say exactly what one says.
            self._sweep_due = now + IDLE_SWEEP_PERIOD_S
            if self._sweep_sent:
                # ONE LINE PER SWEEP, at debug, and pinned out of the wire log.
                # 25 reads and 25 echoes every ten seconds would bury the eight
                # lines that answer anything, which is the same reason
                # `--verbose-midi` is a separate question from `--log debug`.
                log.debug("cc sweep: %d reads out, %d answered",
                          self._sweep_sent, self._sweep_answered)
            self._sweep_sent = self._sweep_answered = 0
            self._sweep_queue = list(self._readable)

        while self._sweep_queue:
            param = self._sweep_queue.pop(0)
            if self._busy(param):
                continue
            if self._read(param, now):
                self._sweep_sent += 1
            # Whatever came of it, this tick has done its one message. A read
            # that was refused is not retried — the next sweep is a period away
            # and says everything this one would have.
            return

    def _busy(self, param) -> bool:
        """Whether this parameter still has a write queued.

        A READ LANDING MID-DRAG FIGHTS THE DRAG. The driver coalesces per
        parameter and flushes on the tick, so a queued change is a value the
        instrument has not been told yet — reading in that window asks the
        device about a value we are in the middle of setting, and the echo would
        answer with the old one.

        BELT AND BRACES TODAY, and said out loud rather than left to be
        discovered: `flush` is registered before `cc-sweep`, so the queue is
        drained on the same tick before this is asked, and there is no reachable
        state in which it is not. What actually keeps a read off a control
        somebody is using is two rules elsewhere — the shared predicate stops
        the whole sweep for IDLE_POLL_AFTER_S after ANY touch, and `set_value`
        drops that parameter from the sweep IN PROGRESS and cancels its
        outstanding read. Those are rules; a comparison of two three-second
        windows would have been a coin flip. This clause is what would still
        hold if the flush ever moved.
        """
        return param.id in self._driver.pending

    def _read(self, param, now: float) -> bool:
        """Put one channel-2 no-op on the wire and remember it is outstanding.

        The order matters both ways. The table is asked FIRST, because a second
        no-op for a CC already awaiting an echo cannot be told from the first
        one's answer; and the entry is withdrawn if the send did not happen, so
        a shut gate or a missing port never leaves a read outstanding for
        something that was never asked.
        """
        if param.midi.kind != "cc" or param.midi.cc is None:
            # `Driver.read` refuses this too, but not before the table has been
            # told about a read keyed on `cc=None`. Asked here so that the table
            # is never handed an address that is not one.
            return False
        if not self._conversation.read_sent(param.id, param.midi.cc, now):
            return False
        if not self._driver.read(param):
            self._conversation.cancel_read(param.id)
            return False
        self._arm_read_backstop()
        return True

    def _answer_reads(self) -> None:
        """Everything admitted during this tick's `router.poll()`.

        A READ ANSWER IS ONE `ValuesChanged` AND NEVER A FACET. It says nothing
        about the name, the labels, the patch, the ribbon or the mod-slider
        link, it can never light or clear the reading indicator, and it cannot
        end a foreground wait — the same event a dump's values arrive on, which
        is what keeps the surface ignorant of where a value came from.

        NEITHER TIER EVER WRITES THE DATABASE. A sweep says what a parameter
        holds NOW, which is precisely what a snapshot must not be: a cached dump
        means "as it LOADS", not "as it was last seen". So there is no
        `RecordInstruction` here at all — a read is not a statement about a
        preset.
        """
        if not self._echoes:
            return
        echoes, self._echoes = self._echoes, []
        for param_id, value in echoes:
            if not self._canary.settled and param_id == self._canary.param_id:
                self._canary.echo(value)
                self._judge()
                continue
            self._sweep_answered += 1
            # CLAMPED AGAINST THE PARAMETER'S OWN RANGE, exactly as
            # `values_from_dump` does — the two paths must not disagree about
            # what a device reading means, or a value would land differently
            # depending on which of them happened to carry it. A no-op today,
            # since every readable parameter is declared 0..127 and the echo is
            # 7-bit; it stops being one the moment a narrower range is declared.
            #
            # THE ECHO IS 7-BIT AND CARRIES NO FRACTION PREFIX, even on a macro,
            # so `bits=7` is the honest resolution and not a default.
            param = self._map.by_id(param_id)
            reading = Reading(max(param.lo, min(param.hi, value)), bits=7)
            self._publish_values({param_id: reading})
        self._arm_read_backstop()

    # ── Is the no-op still a no-op? (canary.py) ──────────────────────────

    def _check_the_convention(self, now: float) -> None:
        """Read one parameter three times and hold it against the dump.

        THE BASELINE COMES FROM A DUMP AND NEVER FROM `self._values`, which is a
        mixture of what the device said and what this app sent. Taken lazily, at
        the moment the check starts, rather than pinned when the connection was
        made: the freshest statement the device has made is the one with the
        least room for a front-panel edit to have moved the value in between,
        and a check that fails for that reason would disable reads over a
        coincidence.

        With no dump yet there is nothing to check against, and nothing happens
        — no attempt is spent. The connect handshake asks for one, so this is a
        wait of about a second and a half at worst.
        """
        if not self._canary.started:
            chosen = self._canary_baseline()
            if chosen is None:
                return
            self._canary.watch(*chosen)
        if self._canary.spent:
            if self._canary.param_id in self._conversation.reads:
                # OUT OF ATTEMPTS, BUT NOT OUT OF ANSWERS. Declaring silence
                # here would condemn the last read ~16 ms after it went out,
                # before any echo could arrive — the project's own trap of
                # concluding from a window in which nothing had yet happened.
                return
            # ...and now it is out of both, which has to be SAID. A check that
            # simply stopped would sit at UNKNOWN for the session: reads off,
            # the sweep called every frame to do nothing, and not a line in the
            # log — the stale-latch shape, one more time.
            self._canary.missed()
            self._judge()
            return
        # THROUGH THE SAME PATH AS EVERY OTHER READ, so it is behind the recall
        # gate, refuses to stack on its own CC, and gets the same deadline. The
        # per-CC refusal is what serialises the three: the second read is not
        # sent until the first has been answered or has expired.
        param = self._map.by_id(self._canary.param_id)
        if self._read(param, now):
            self._canary.sent()

    def _canary_baseline(self) -> tuple[str, int, str] | None:
        """The parameter to test, the value the device last stated for it, and
        WHICH INSTRUMENT STATED IT.

        All three off ONE dump, deliberately. The firmware could equally be
        read from `self._identity`, which is usually the same string — but
        "usually" is the gap: a replug between the dump and the check would
        leave the verdict naming one instrument's firmware beside another
        instrument's baseline, and a log line that mixes two sessions is worse
        than one that omits the version entirely. Taking both from the same
        object makes that unrepresentable rather than unlikely.
        """
        dump = self._last_dump
        if dump is None or not dump.ch1_cc:
            return None
        preferred = [p for p in self._readable if p.id == CANARY_PARAM]
        for param in preferred + [p for p in self._readable if p.id != CANARY_PARAM]:
            current = dump.ch1_cc.get(param.midi.cc)
            if current is not None:
                return param.id, current, dump.identity
        return None

    def _judge(self) -> None:
        """Act on the canary's verdict, once."""
        if not self._canary.settled:
            return
        if self._canary.passed:
            log.info("%s", self._canary.verdict())
            return

        log.warning("%s", self._canary.verdict())
        self._sweep_queue.clear()
        if self._canary.moved_to is None:
            # Nothing answered, so nothing is known to have moved. Writing a
            # value back on the strength of a silence would be this project's
            # own trap — concluding from a window in which nothing happened —
            # and could overwrite a front-panel edit made since.
            return
        # PUT IT BACK. The probe script restores what it touched for exactly
        # this reason, and here the damage is one parameter moved by a message
        # this app sent while claiming to be reading. Queued rather than forced,
        # so it still waits out a recall like everything else.
        try:
            param = self._map.by_id(self._canary.param_id)
        except KeyError:                       # cannot happen; belt and braces
            return
        log.warning("putting %s back to %d", param.id, self._canary.baseline)
        self._driver.set(param, self._canary.baseline)

    def _idle_for(self, now: float) -> float:
        return now - (self._last_touch if self._last_touch is not None else now)

    def _touch(self, now: float) -> None:
        self._last_touch = now

    # ── The backstops ────────────────────────────────────────────────────

    def _arm_sync_backstop(self) -> None:
        wait = self._conversation.wait
        if wait is not None:
            self._scheduler.arm("sync-backstop", wait.deadline)

    def _sync_expired(self, now: float) -> None:
        """The wait ran out of patience. A transition, never a resting state."""
        expiry = self._conversation.check_deadline(now)
        if expiry is None:
            return

        # ABANDON THE COLLECTION FIRST, whichever way this goes. A solicited
        # capture the device never answered is still open, and while it is, the
        # collector refuses every `request_dump` — so the retry below would be a
        # silent no-op and the idle poll would never ask again for the rest of
        # the session.
        self._collector.abandon()

        if expiry.action is ExpiryAction.RETRY:
            # ASK ONCE MORE BEFORE GIVING UP. A dump is the only thing that can
            # correct the surface, and until this existed the panel kept the
            # previous preset's values until the idle poll came round — up to
            # thirteen seconds later. Once, and only once: `retried` is on the
            # wait, so this can extend a wait but never loop.
            log.warning("%s", expiry.reason)
            if self._driver.connected:
                self._ask(now)
            self._arm_sync_backstop()
            self.events.publish(SyncExpired(reason=expiry.reason, retrying=True))
            self._publish_reading()
            return

        log.warning("%s", expiry.reason)
        self.events.publish(SyncExpired(reason=expiry.reason, retrying=False))
        self._publish_reading()
        # GIVING UP, not retrying — the RETRY branch above returns before this.
        # The device went quiet mid-load and did not answer a second ask, which
        # is one of the two shapes a wedged instrument has.
        self._alarm(f"gave up waiting: {expiry.reason}")

    def _arm_read_backstop(self) -> None:
        """One deadline covers the whole table — the soonest one.

        Re-armed whenever the table changes, so it always names a read that is
        really outstanding. When the table empties it is disarmed rather than
        left pointing at nothing: a deadline for a question nobody asked is the
        stale-lock shape again, at the smallest scale this system has.
        """
        due = self._conversation.reads.next_deadline
        if due is None:
            self._scheduler.disarm("read-backstop")
        else:
            self._scheduler.arm("read-backstop", due)

    def _reads_expired(self, now: float) -> None:
        """Echoes that never came. Dropped, and said so — never retried.

        The next sweep is IDLE_SWEEP_PERIOD_S away and says everything the lost
        one would have, so a retry here would be a second schedule for one job.
        What must not happen is the entry staying: an outstanding read blocks
        its own CC for the rest of the session, and twenty-five of those would
        silently turn the cheap tier off with nothing anywhere saying why.
        """
        for read in self._conversation.expire_reads(now):
            log.debug("no echo for %s (cc %d) in %.1fs — dropped; the next "
                      "sweep is %.0fs away", read.param_id, read.cc,
                      now - read.sent_at, IDLE_SWEEP_PERIOD_S)
            if not self._canary.settled and read.param_id == self._canary.param_id:
                self._canary.missed()
                self._judge()
        self._arm_read_backstop()

    def _gate_expired(self, now: float) -> None:
        """The device never reported back after a recall.

        A BACKSTOP, NOT A TIMEOUT — nobody should ever see it fire. Without one
        the gate is only ever opened by a dump, so an instrument that goes quiet
        mid-load would mute the surface for the rest of the session.
        """
        if not self._driver.recall_gate.closed:
            return
        log.warning("no answer %.0fs after a recall — releasing the transmit "
                    "gate; the instrument may not have changed preset",
                    RECALL_SILENCE_S)
        self._driver.open_gate()
        # THE DOCUMENTED CRASH'S OWN SIGNATURE. "Either the preset doesn't
        # change (best case) or the Osmose goes insane and requires a reboot" —
        # and from here the two look identical, which is exactly why the last
        # few hours of the wire are worth keeping.
        self._alarm("no answer to a recall — the transmit gate expired")

    # ── Hotplug ──────────────────────────────────────────────────────────

    @staticmethod
    def _rescan(transport) -> None:
        """Open it, or drop it if the port it holds has gone away."""
        if transport is None:
            return
        if transport.is_open:
            # Unplugged: rtmidi keeps handing out a dead port, so compare the
            # name we hold against the live list rather than trusting is_open.
            if getattr(transport, "gone", lambda: False)():
                transport.close()
        else:
            transport.open()

    def _hotplug(self, now: float) -> None:
        """A poll, because RtMidi has no hotplug notification of any kind.

        Runs in both modes: a cable pulled mid-scan is precisely the case where
        the surface must notice.
        """
        transport = self._router.get(HAKEN)
        if transport is None:
            return
        # WHAT WE LAST TOLD ANYBODY, not what the transport says right now. It
        # starts False, so the very first frame greets an instrument that was
        # already plugged in when the process started — which is the ordinary
        # case and the one v1 needs a separate `attach()` for. Reading the
        # driver here instead would make startup the one connection that never
        # gets ConfigToMidi turned on.
        was = self._connected
        self._rescan(transport)
        # The keyboard port comes and goes with the same cable and is a SEPARATE
        # port that has to be reopened in its own right. Its state affects
        # nothing but the idle timer — but leaving it out meant it never
        # reopened after a replug and the panel started dimming under someone's
        # hands again.
        self._rescan(self._router.get(KEYS))

        now_connected = self._driver.connected
        if now_connected != was or self._driver.port_name != self._port_name:
            self._connected = now_connected
            self._port_name = self._driver.port_name
            self.events.publish(DeviceStatus(connected=self._connected,
                                             port_name=self._port_name))
        if now_connected and not was:
            # Re-seed after a replug: whatever the device did while it was away,
            # our idea of its state is now stale. Order matters — the reply to
            # the request is itself a dump, so change reports go on first.
            self._driver.enable_change_reports()
            self.resync()
            # ...AND THE READ CONVENTION IS CHECKED AGAIN. This may be a
            # different instrument, or the same one on new firmware — the check
            # is per connection because that is the granularity at which the
            # answer can change. Reads are off until it passes.
            self._canary = ReadCanary()
            self._sweep_queue.clear()
            # ...and so is what we believe we are talking TO. Keeping it would
            # let a verdict name the firmware of the instrument that was
            # unplugged, which is the one thing this field exists to prevent.
            # PUBLISHED as well as cleared, since 2026-08-03 the device menu
            # draws it: a menu still naming the old firmware beside a fresh
            # connection would be asserting something about an instrument
            # nobody has heard from.
            if self._identity:
                self.events.publish(DeviceIdentity(stated=""))
            self._identity = ""
            # The load report goes with it — it described the instrument that
            # was unplugged. `_publish_dsp_usage` says nothing if there was
            # nothing to withdraw.
            self._dsp_usage = {}
            self._publish_dsp_usage()
        elif was and not now_connected:
            # Nothing outstanding can be answered by an instrument that is not
            # there, and an indicator lit for an answer that cannot come is the
            # exact failure the backstops exist to prevent.
            self._conversation.device_lost()
            self._collector.abandon()
            self._abort_setting("the instrument went away")
            self._scheduler.disarm("sync-backstop")
            # `device_lost` cleared the read table; the deadline that named it
            # has to go with it, or it fires against an empty table for ever.
            self._scheduler.disarm("read-backstop")
            self._sweep_queue.clear()
            # ...AND A SCAN ENDS HERE, which is what `Conversation.device_lost`
            # already says happens ("a cable pulled mid-scan ends the scan
            # through that path") and what nothing actually did. Through
            # `cancel()`, so the mode is still cleared in exactly one place —
            # the scanner reporting finished, on the next pump — and the lock
            # goes with it. The alternative is what v1 does: `request_state` is
            # refused for ever, the machine sits in SETTLE_WAIT saying nothing,
            # and SCAN_LOCK is held for the rest of the session by a scan that
            # cannot advance. Every slot already read is committed, and
            # `unscanned` resumes from exactly there.
            if self._scanner is not None:
                scan_log.warning("the instrument has gone away — stopping the "
                                 "scan at slot %d of %d", self._scanner.index,
                                 self._scanner.total)
                self.cancel_scan()
            self._publish_reading()

    # ── A recall, in order, as policy (spec §7.1) ────────────────────────

    def recall(self, bank: int, program: int) -> None:
        """Recall a preset. No follow-up read is needed: with ConfigToMidi set
        the device announces the load itself, and that dump is collected.

        THE ORDER OF THE FIVE STEPS BELOW IS THE POLICY, and each of them was a
        bug before it was a step.
        """
        if self._conversation.mode is Mode.SCANNING:
            # A scan owns the instrument. The refusal is here rather than in the
            # conversation because it is a question about transmitting.
            log.warning("ignoring a recall of bank %d program %d: a scan owns "
                        "the instrument", bank, program)
            return
        # A RECALL IS THE FORMULA UNDO, so what was poked is no longer so —
        # whether or not `_formula_written` says anything was (step 3b below
        # keys on that flag to drop the HELD BLOCK; this is the record a
        # saved setting is built from, and it must never outlive the pokes).
        # After the scan refusal, because a refused recall changes nothing.
        self._formula_edits.clear()
        # ...AND A SETTING BEING APPLIED STOPS, sending nothing more: what is
        # left of it is aimed at the preset this recall is leaving.
        # `recall_setting` arms its own applier only after this returns.
        self._abort_setting("a preset was recalled")
        now = self._now

        # 0. THE HORIZON, BEFORE ANYTHING IS ASKED. A recall does not open a
        #    capture, so reading it late happens to work here — but writing it
        #    inline at step 4 makes this look like the same expression that is
        #    WRONG for a solicited dump, and the two paths should not differ by
        #    where a reader has to notice a subtlety. Read it first, everywhere.
        horizon = self._collector.current_capture_id

        # 1. SEED FROM WHAT IS ALREADY KNOWN. A recall replaces everything at
        #    once and the device takes ~1.4 s to say what with; there is no
        #    narrower question to ask, so the only way to answer at the moment
        #    of the tap is to have kept the answer.
        supplied: set[str] = set()
        predicted = self._seed(bank, program, supplied)

        # 2. ONE `Stale`, AFTER THE SEED, computed from what the seed answered.
        #    Marking everything stale first and letting the seed unmark as it
        #    goes emits TWICE, so a cached recall — the case with no window of
        #    wrongness at all — blinks its knobs out and back. In v1 that
        #    happens not to PAINT twice because Qt paints no frame until the
        #    call stack unwinds; that is a true fact about Qt and not something
        #    to rest correctness on. Nor is the answer to predict here what the
        #    seed will manage: that is a second copy of the rule, and the two
        #    would part.
        self._set_stale({facet: facet not in supplied for facet in STALE_FACETS})

        # 2b. LET GO OF THE KEYBOARD, for the same reason step 2 exists. What
        #     was sounding belongs to the preset being LEFT, and the instrument
        #     does say so itself — all-sound-off on all twelve member channels,
        #     in every recall capture in the corpus — but not until the recall
        #     has landed, and the surface knows it left. Nothing is transmitted;
        #     this only forgets.
        self._keyboard.release_all()

        # 3. AND ONLY NOW SEND IT. The gate closes as it leaves.
        self._driver.select_preset(bank, program)
        self._scheduler.arm("recall-gate-backstop", now + RECALL_SILENCE_S)

        # 3b. A RECALL IS THE FORMULA EDITOR'S ONLY UNDO, and this is where
        #     the undo is made visible. A recall of a DIFFERENT preset drops
        #     the held block in `_publish_identity`; a recall of the SAME
        #     preset — RESET, exactly the undo the editor's own note promises
        #     — changes no name and would leave a block carrying our pokes on
        #     screen while the instrument has just put the formula back.
        #     Only after a write, deliberately: an unwritten block is still a
        #     true description of the stored formula, and dropping it on
        #     every recall would blank a read nobody's edit invalidated.
        if self._formula_written:
            self._formula_written = False
            self._formula_wanted = None
            self._scheduler.disarm("formula-backstop")
            self._publish_formula(FormulaRead())

        # 4. Arm the conversation with what it needs to recognise the answer.
        self._conversation.recall_sent((bank, program), predicted, horizon, now)
        self._arm_sync_backstop()
        self._touch(now)
        log.debug("recall bank %d program %d — waiting for the device",
                  bank, program)
        self._publish_reading()

    def _seed(self, bank: int, program: int, supplied: set[str]) -> str:
        """Fill the surface from what is already known, without waiting.

        It is a PREDICTION and the dump overwrites it. If the two disagree the
        device wins, which is the right way round — but they only disagree if
        the preset was edited since it was last seen, and then the prediction
        was still closer than a row of roman numerals.

        Returns the name it predicted, or "" if it could not, and fills
        `supplied` with the facets it answered for. THE CALLER DOES NOT PREDICT
        WHAT THIS WILL MANAGE; that is the whole reason `supplied` is filled
        here rather than reasoned about there.
        """
        def note(*facets: str) -> None:
            supplied.update(facets)

        try:
            row = self._store.at(bank, program)
        except Exception as exc:  # noqa: BLE001 — see below
            # Not fatal — but it was silent, and a store that will not open is
            # exactly the state in which the panel shows roman numerals for a
            # second and a half and nobody can say why.
            log.debug("seed: database would not open (%s)", exc)
            return ""
        if row is None:
            log.debug("seed: nothing known about bank %d program %d — the panel "
                      "keeps its placeholders until the dump lands", bank, program)
            return ""

        # The row answers these three outright, so they were never out of date
        # for this recall — which is the whole reason the seed exists.
        macros = list(row.macros or [])
        self._publish_labels({f"macro_{i}": name
                              for i, name in enumerate(macros, start=1) if name})
        self._publish_identity(name=row.name or "", author=row.author or "",
                               tags=tuple(row.tags or ()))
        note("name", "labels", "info")

        # The scanned slider assignment is only a prediction if the preset is
        # still allowed to set one. With `PresPed` on it is not: the pedal keeps
        # whatever the player chose, and predicting the preset's would mark the
        # wrong macro as linked for the second and a half until the dump lands.
        if row.slider_macro is not None and not self._pedals_preserved():
            self._publish_slider(row.slider_macro)

        # AND THE VALUES, if this preset has been loaded before. Without this
        # the macro NAMES changed instantly and every knob, the whole FX page
        # and the patch detail went on showing the previous preset for ~1.4 s.
        cached = self._store.snapshot_for(bank, program)
        if cached:
            remembered = dump_from_snapshot(cached)
            as_loaded = values_from_dump(remembered, self._map)
            self._publish_values(as_loaded)
            # THE CACHE IS "AS IT LOADS" BY ITS OWN RULE, so it is the homes
            # outright — no question of whether anything has been touched.
            self._note_homes(as_loaded)
            note("values")
            # THE PATCH VIEW IS NOT ON THE CRITICAL PATH AND MUST NOT BE ON IT:
            # `patch_from_dump` is 0.15 ms on a Mac and 9.42 ms on the Pi, which
            # is most of the seed, and what it renders is a modal that is SHUT
            # at the moment somebody taps a preset.
            self._defer_patch(remembered)
            # ...but the BADGE is on the critical path, deliberately: it is
            # drawn behind the name. A snapshot taken before the patch was
            # decoded has no cells and leaves the previous badge up rather than
            # blanking it — the answering dump fills it in.
            if remembered.cells:
                self._publish_ribbon(remembered.cells)
                note("ribbon")
        log.debug("seed: %r — %d macro names, %d tags, %s", row.name,
                  len([m for m in macros if m]), len(row.tags or ()),
                  "values from the cached dump" if cached else
                  "NO VALUES — never loaded, so the knobs stay put until the dump")
        return row.name or ""

    def _pedals_preserved(self) -> bool:
        """Whether the device is currently holding pedal assignments across
        loads. Read from the last dump rather than from the surface, because the
        flag can equally have been set on the Osmose's own menu."""
        dump = self._last_dump
        return bool(dump is not None and dump.mat(int(haken.Mat.PRES_PED)))

    # ── One dump, admitted ───────────────────────────────────────────────

    def _apply_dump(self, dump: Dump, capture: CaptureInfo, now: float) -> None:
        """What to do with a finished dump — the whole of it a `Decision`.

        v1 spends 180 lines here. Everything that was reasoning is now in
        `Conversation.admit`; what is left is doing what it said.
        """
        # Before the scan guard, exactly as v1 has it: `_pedals_preserved` and
        # the scanner's seed both read this, and a dump volunteered during a
        # scan is still the truest thing we know about what is loaded.
        self._last_dump = dump
        self._note_identity(dump)
        self._note_dsp_usage(dump)

        was_reading = self._conversation.reading
        decision = self._conversation.admit(dump, capture, now)
        log.debug("%s", decision.reason)

        if decision.applied:
            self._apply_facets(dump, decision.facets)
        if decision.ends_wait:
            self._scheduler.disarm("sync-backstop")
        if self._conversation.reading != was_reading:
            # ...BUT NOT BEFORE THE PATCH IT ANNOUNCED IS ON SCREEN. `READING
            # DEVICE` means *what you are looking at is not current yet*, and
            # `_apply_facets` DEFERS the patch build to the next tick — 9.42 ms
            # of column packing on the Pi, for the content of a modal. So the
            # indicator was going out a frame before the last thing it was
            # reporting on had been built, and the panel spent that frame
            # showing the previous preset's patch with nothing saying so.
            #
            # DEFERRED THROUGH THE SAME QUEUE rather than timed, because the
            # queue already answers the question: `Scheduler.defer` is
            # insertion-ordered and `_defer_patch` went in first, so this runs
            # immediately after the build it is waiting on and no number has to
            # be guessed. If no build was deferred there is nothing to wait for
            # and it goes out now, which is the ordinary case for an
            # announcement.
            if self._scheduler.deferred("patch-build"):
                self._scheduler.defer("reading-off", self._publish_reading)
            else:
                self._publish_reading()
        if decision.record is not None:
            self._remember(dump, decision.record)

        # ── THE FORMULA, AFTER THE FACETS AND NEVER BEFORE ───────────────
        #
        # `_apply_facets` is what publishes a preset change, and a preset
        # change drops the block AND any outstanding request. Asked FIRST,
        # this adopted a block out of the very dump that then threw it away —
        # one publication saying `read` and one saying `none`, for a formula
        # nobody could still be looking at. Ordering, not a second guard: a
        # request made about the preset you have just left may not be answered
        # by a dump of the one you are now in.
        #
        # The guard within it is in the DATA, exactly as the identity's is: a
        # dump carrying no block for the selector that was asked for says
        # nothing about it and is passed over.
        self._note_formula(dump)

        # ── A SAVED SETTING STARTS HERE, AFTER THE FORMULA AND THE FACETS ──
        #
        # Only an APPLIED dump, and only the one the applier recognises: a
        # configuration of the setting's own preset, out of a capture opened
        # after the recall. `admit` ACCEPTS a leftover that names the awaited
        # preset, so the capture id is passed for the applier's horizon. Its first step is DEFERRED, and deferred
        # AFTER `_apply_facets` queued "patch-build" — `Scheduler.defer` runs
        # in insertion order — so the CONFIG phase compares against this
        # preset's `_matrix_config` and not the seed's or the last preset's.
        applier = self._applier
        if (decision.applied and applier is not None
                and applier.on_dump(dump, capture.id, self._now)):
            log.info("setting %r: %r has loaded — applying what differs",
                     applier.name, applier.preset_name)
            self.events.publish(SettingApply(state="applying",
                                             name=applier.name))
            self._scheduler.defer("setting-apply",
                                  lambda: self._pump_setting(self._now))

        if decision.applied:
            # The cell count is here rather than left to `--log debug` because
            # it is the ONLY way to tell from outside that the patch was read:
            # the badge is the one thing on the surface with no stream to name,
            # so a dump that carried no patch points and one that carried
            # twenty-five look identical on this line without it. And the panel
            # itself cannot be checked over ssh — X scans out its own DRM
            # buffers, so /dev/fb0 is a stale legacy view.
            log.info("synced from device: %d messages, streams %s, %d patch "
                     "points, preset %r", dump.message_count,
                     sorted(dump.streams_seen), len(dump.cells), dump.preset_name)

    def _note_identity(self, dump: Dump) -> None:
        """Learn which instrument this is, from a dump that happened to say.

        SAID ONCE PER CONNECTION AND NEVER REPEATED. The identity rides in
        every config dump, and the idle poll asks for one every ten seconds, so
        logging it on arrival would be a line every ten seconds saying nothing
        new. It is logged when it CHANGES, which for one instrument on one
        cable is exactly once.

        AND WHEN IT CHANGES WITHOUT A REPLUG, THAT IS THE POINT OF THE WHOLE
        THING. Several findings in CLAUDE.md and docs/OSMOSE_MIDI_PROTOCOL.md
        are flagged "re-run after a firmware update" — the channel-2 read
        convention above all, where being wrong means writing 25 parameters
        every ten seconds while nobody is touching anything — and until now
        there was no way to know an update had happened. A firmware that is not
        the one recorded here is worth a WARNING rather than an info line: it
        does not stop anything, and it is the trigger for every one of those
        re-runs.

        NOT GUARDED ON `substantive`, and it does not need to be. An
        announcement carries no identity CCs at all, so `dump.identity` is
        empty and this returns — the guard is in the wire rather than in a
        flag, which is the rare case where reading the data is enough.
        """
        stated = dump.identity
        if not stated or stated == self._identity:
            return
        if self._identity:
            log.warning("THE INSTRUMENT IS NOT WHAT IT WAS: %s, where it said "
                        "%s. Every finding flagged 're-run after a firmware "
                        "update' is now due — see docs/OSMOSE_MIDI_PROTOCOL.md",
                        stated, self._identity)
            # ...AND FOR ONE INSTRUMENT ON ONE CABLE IT MEANS IT REBOOTED,
            # which is the thing the ring exists for. A firmware update is the
            # benign reading and it does not happen mid-session.
            self._alarm(f"the instrument changed under a live connection: "
                        f"{self._identity} -> {stated}")
        else:
            log.info("device: %s — stated in the dump, never asked for "
                     "(it answers no discovery request)", stated)
        self._identity = stated
        # The device menu draws this, so learning it is news — and the early
        # return above is the flicker guard: a volunteered dump carries no
        # identity CCs, `stated` is empty, and nothing is published, so the
        # menu keeps the session's answer rather than blanking every time
        # somebody changes a preset at the instrument.
        self.events.publish(DeviceIdentity(stated=stated))

    @property
    def identity(self) -> str:
        """`"firmware 10.52, Osmose"`, or empty until the device has said."""
        return self._identity

    def _note_dsp_usage(self, dump: Dump) -> None:
        """Learn what the DSPs are carrying, from a dump that happened to say.

        THE SECONDARY PATH, and it is the wire read in `_on_message` that
        carries the live app: the trio precedes the announcement's first
        `ccStream` and a recall opens no capture, so on the panel no
        collection ever holds it. This path exists for the captures that DO —
        a solicited capture open when a recall lands (the poll/recall
        collision), and everything driven from recorded files, where the
        decoder is the only reader there is. Both paths mutate one dict and
        `_publish_dsp_usage` compares, so they cannot disagree.

        An empty `dsp_usage` means THIS DUMP DID NOT SAY and must not blank
        the reading — the guard is in the wire rather than in a flag, exactly
        as the identity's is.
        """
        if not dump.dsp_usage:
            return
        self._dsp_usage.update(dump.dsp_usage)
        self._publish_dsp_usage()

    def _publish_dsp_usage(self) -> None:
        """Say the load once, when it moved. Safe on the tick, and only ever
        called from one — publication from inside a MIDI read is what the
        collector goes to trouble to make impossible, so `_on_message` only
        mutates and this announces. A comparison rather than a flag, because
        two writers keeping a flag in step is the kind of agreement that
        quietly stops being one."""
        if self._dsp_usage != self._dsp_usage_published:
            self._dsp_usage_published = dict(self._dsp_usage)
            self.events.publish(DspLoad(loads=dict(self._dsp_usage)))

    def _apply_facets(self, dump: Dump, facets: Facet) -> None:
        """Apply only what this dump is entitled to overwrite.

        A DUMP IS A PARTIAL STATEMENT. A preset change sends a ~20-message
        announcement carrying the name and then the ~650-message config a second
        later; applying the first as though it were the whole truth wiped all
        six macro names, the author, the tags and the mod-slider link.
        `Conversation.facets_for` is where that is decided; this is where it is
        obeyed.
        """
        cleared: dict[str, bool] = {}

        if Facet.VALUES in facets:
            stated = values_from_dump(dump, self._map)
            self._publish_values(stated)
            if self._homes_armed and self._conversation.clean_since_identity:
                self._note_homes(stated)
            if dump.matrix:
                # The configuration has spoken, so every later dump is the
                # idle poll: it reports whatever a hand has done since,
                # including on the instrument's own knobs, which never pass
                # `note_user_send`.
                self._homes_armed = False
        if Facet.NAME in facets:
            self._publish_identity(name=dump.preset_name)
            cleared["name"] = False
        if Facet.LABELS in facets:
            self._publish_labels(labels_from_dump(dump, self._map))
            cleared["labels"] = False
        if Facet.INFO in facets:
            self._publish_identity(author=parse_author(dump.control_text),
                                   tags=tuple(parse_tags(dump.control_text)))
            cleared["info"] = False
        if Facet.SLIDER in facets:
            self._publish_slider(macro_driven_by_pedal2(dump))
        if Facet.RIBBON in facets:
            # Synchronous, unlike the patch detail: this is drawn above the
            # preset's NAME, so it has to be right in the frame the name appears
            # in. It can afford to be — sixty-one stripes off a few dozen cells,
            # where `patch_from_dump` is 9.42 ms of column packing.
            self._publish_ribbon(dump.cells)
            # ...and if somebody asked, judge what we wrote against what came
            # back. HERE rather than in `_publish_ribbon`, which is gated on
            # the cells having CHANGED — a write the device rejected outright
            # changes nothing, and a verify that silently never answered
            # because the patch is identical is the worst possible reading of
            # "no reply".
            self._judge_the_patch(dump.cells)
            self._configured_name = dump.preset_name
            cleared["values"] = False
            cleared["ribbon"] = False
        if Facet.PATCH in facets:
            self._defer_patch(dump)

        if cleared:
            self._set_stale({**self._stale, **cleared})

    def _remember(self, dump: Dump, instruction) -> None:
        """File what this dump said about the preset that is loaded.

        Every preset change already delivers name, author, tags and macro
        labels; before this they were shown once and thrown away, so the
        database only ever learned from a deliberate scan. Now simply playing
        the instrument fills it in.
        """
        observation = observation_from_dump(dump, instruction)
        if observation is None:
            return
        if instruction.clean:
            log.debug("cached the dump for %r (%d matrix, %d formula, %d ch1)",
                      observation.name, len(dump.matrix), len(dump.formula),
                      len(dump.ch1_cc))
        try:
            result = self._store.record(observation)
        except Exception as error:  # noqa: BLE001 — broad on purpose, below
            # A store that will not take a write must never stop the surface
            # working; the next dump retries. Broad on purpose — SQLAlchemy
            # raises a family of errors, `UntrustedDatabase` is another, and a
            # locked file on an SD card is a transient one.
            log.error("could not file %r: %s", dump.preset_name, error)
            return
        # WHAT THE ARCHIVE GAINED, IF ANYTHING, and it has to be said here
        # because it cannot be seen from anywhere else: `raw` is a deferred
        # column nothing on the panel draws, and the store's own rule refuses a
        # capture that says less than the one already held, so "playing the
        # instrument keeps the library fresh" is otherwise a claim with no
        # evidence. There is no way to screenshot the Pi's panel over ssh; the
        # log is the whole of what can be checked remotely.
        if result.captured:
            log.debug("kept %d bytes of %r verbatim (%d messages, streams %s)",
                      len(observation.raw.data), observation.name,
                      observation.raw.messages, sorted(observation.raw.streams))
        # ONLY WHEN SOMETHING THE BROWSER DISPLAYS MOVED. The idle poll brings a
        # dump every ten seconds and a snapshot is written each time; rebuilding
        # a several-hundred-item model for that would stutter the surface for a
        # difference nobody can see.
        if result.changed:
            self.events.publish(LibraryChanged())

    # ── Commands from the surface ────────────────────────────────────────

    def set_value(self, param_id: str, value: int) -> None:
        """The surface's sink for a control that moved."""
        try:
            param = self._map.by_id(param_id)
        except KeyError:
            log.error("no such parameter: %r", param_id)
            return
        self._touch(self._now)
        # ...and whatever the device reports from now on is no longer this
        # preset AS IT LOADS. A cached snapshot has to mean "what you get when
        # you recall this", or recalling it would restore somebody's half-hour-
        # old tweak and the dump would then contradict it 1.4 s later.
        self._conversation.note_user_send()
        # THE SAME RULE AT PARAMETER GRANULARITY, and in two halves. An echo
        # answering a question asked BEFORE the finger landed is stale by the
        # time it arrives, and applying it would drag this knob backwards under
        # that finger — so the outstanding read is cancelled. And the sweep IN
        # PROGRESS drops it, so a read for this parameter is not sent a tick
        # later either: the sweep is paced over ~400 ms and a touch can land in
        # the middle of one. Both are rules rather than a comparison of two
        # three-second windows, which would have been a coin flip.
        self._sweep_queue = [p for p in self._sweep_queue if p.id != param_id]
        if self._conversation.cancel_read(param_id):
            self._arm_read_backstop()
        clamped = max(param.lo, min(param.hi, int(value)))
        # A discrete choice has no stream of intermediate values to collapse,
        # so waiting a tick would just be lag.
        if param.widget == "segmented":
            self._driver.flush_now(param, clamped)
        else:
            self._driver.set(param, clamped)
        # The surface already shows this; recording it keeps the engine's
        # picture in step, so the dump that echoes it back is a no-op.
        self._values[param_id] = Reading(clamped, bits=7)

    # ── The one write into the EaganMatrix's own wiring ──────────────────
    #
    # ALL FOUR FORMS ARE WRITTEN. The per-form notes below are kept because
    # the DEGREES OF ATTESTATION they record are still the reason each is
    # shaped the way it is:
    #
    #   MUTE   `matSetMute`/`matClrMute` (122/123) against the cell ccRow/ccCol
    #          state. The Haken Editor's own space bar, read out of its source
    #          — docs/HAKEN_EDITOR_EVIDENCE.md §1 — and the SMALLEST observable
    #          change this protocol has for a patch point: the connection, its
    #          formula and its constants are all left alone and only `matDisBit`
    #          moves. It is also what `probe_matrix_write.py test` uses, for
    #          that reason.
    #   NUDGE  `ccTask` 88/89. MEASURED 2026-08-02 and it works. It carries NO
    #          ADDRESS — it acts on the device's own cursor, and this Osmose
    #          does not say where that is (`matSelPos` drew no reply) — so
    #          `nudge_cell_at` states the address first. OFF THE SURFACE BY
    #          THE OWNER'S CHOICE ("+/- don't seem to be used much"), not
    #          because it is unproven: the road is kept and
    #          `test_EVERY_edit_on_the_band_reaches_the_model` pins it.
    #   SET    a bare ccRow/ccCol/ccMatVal — the one form the editor never
    #          uses, and MEASURED anyway on 2026-08-03: create and delete both
    #          land and both reverse. It is the value picker's whole mechanism
    #          and `wiring.py` connects it to `Matrix.valueRequested`.
    #   CLEAR  `ccMatVal` 0 (`matNC`). The same message; a name for the case.
    #
    # THE CURSOR IS NOT TRUSTED AND IS NOT USED. `haken.set_cell_mute` states
    # the row and the column in the same three messages that carry the
    # operation, which is why this needs no selection on the device and why
    # `Matrix.select` is purely local.

    def cell_now(self, row: int, col: int) -> Cell:
        """What one patch point holds AS FAR AS THIS SESSION KNOWS.

        The outstanding expectation first, the device's last word second, an
        empty cell third. THE ORDER IS THE WHOLE FUNCTION: two edits to one
        cell — mute it, then step it — must compose, and reading the DUMP for
        the second would build it on a value the first has already replaced,
        silently undoing the first. That is a fault only ever visible as "the
        second tap put the first one back".
        """
        address = (int(row), int(col))
        outstanding = self._patch_expect.get(address)
        if outstanding is not None:
            return outstanding.cell
        return self._ribbon.get(address) or Cell(value=0)

    def _pending_now(self) -> tuple:
        """`_patch_expect` as an event carries it. See `PatchWrite.pending`."""
        return tuple(sorted(
            (row, col, i.cell.value, i.cell.muted, i.cell.dec_hi, i.cell.dec_lo)
            for (row, col), i in self._patch_expect.items()))

    def _edit_cell(self, row: int, col: int, messages,
                   intent: patch_points.CellIntent, description: str) -> bool:
        """THE ONE PLACE A MATRIX EDIT LEAVES, whatever kind it is.

        Every editing action on the surface — mute, unmute, set a value, set a
        fractional constant, step, delete — is a `messages` and an `intent` and
        arrives here. That is deliberate rather than tidy: five things have to
        happen to each of them in the same order, and the two that are easy to
        forget are the two that do not fail loudly.

          1. the RECALL GATE. NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY
             — the Osmose goes insane and needs a reboot. A refusal is REPORTED
             and never queued: a value may wait out a recall because the newest
             one wins anyway, but an edit is aimed at a specific cell of a
             specific sound, and one that landed 1.4 s late would be an edit to
             a different preset.
          2. `note_user_send`, so the cached snapshot stops meaning "as this
             preset LOADS" — otherwise recalling it would restore somebody's
             edit and the device would contradict it a second later.
          3. the EXPECTATION, which is what a readback is judged against.
          4. the READBACK, DEBOUNCED. `PATCH_READBACK_S` from the LAST edit, so
             a run of taps costs one ~605-message configuration rather than one
             apiece — and so the correction, when it comes, arrives after the
             taps have stopped rather than repeatedly yanking the picture back
             to a dump taken before the last two.
          5. the PENDING SET on the event, so the panel can draw what was asked
             for at the moment it was asked. The surface shipped without this
             and MUTE was correctly sent, correctly verified, and never lit.

        THE EXPECTATION IS RECORDED ONLY IF SOMETHING LEFT. A refused write
        must not leave a claim behind — the panel would then draw an edit the
        instrument never heard of, which is the one failure worse than a
        control that does not move.
        """
        if not self._driver.connected:
            self.events.publish(PatchWrite(
                state="refused", note="the instrument is not there",
                pending=self._pending_now()))
            return False
        if self._driver.recall_gate.closed:
            self.events.publish(PatchWrite(
                state="refused", note="a preset is loading — try again",
                pending=self._pending_now()))
            return False

        self._touch(self._now)
        self._conversation.note_user_send()
        if not self._driver.send(messages):
            self.events.publish(PatchWrite(
                state="refused", note="nothing left the port",
                pending=self._pending_now()))
            return False

        self._patch_expect[(int(row), int(col))] = intent
        self._scheduler.arm("patch-readback", self._now + PATCH_READBACK_S)
        log.info("matrix %s (%d,%d) — sent, unconfirmed; reading back in %.0fs",
                 description, row, col, PATCH_READBACK_S)
        self.events.publish(PatchWrite(
            state="sent",
            note=f"{description} sent — the Osmose acknowledges nothing; "
                 f"reading back in {PATCH_READBACK_S:.0f}s",
            pending=self._pending_now()))
        return True

    def set_cell_mute(self, row: int, col: int, muted: bool) -> bool:
        """Mute or unmute one patch point WITHOUT touching what it holds.

        The smallest observable change this protocol has, and the one form the
        Haken Editor's own source attests: `matSetMute`/`matClrMute` against
        the cell `ccRow`/`ccCol` state, never `+64` in a value.
        """
        try:
            messages = haken.set_cell_mute(int(row), int(col), bool(muted))
        except ValueError as error:
            log.error("%s", error)
            self.events.publish(PatchWrite(state="refused", note=str(error),
                                           pending=self._pending_now()))
            return False
        held = self.cell_now(row, col)
        # CLAIMS THE MUTE AND NOTHING ELSE. `matSetMute` explicitly leaves what
        # the cell holds alone, so the value rides along to be DRAWN — the
        # panel has to show the cell it is muting — and is never judged. A
        # whole-cell claim here guesses 0 for a value nobody has read, and a
        # dump then reports a disagreement about a write that landed perfectly.
        return self._edit_cell(
            row, col, messages,
            patch_points.CellIntent(cell=replace(held, muted=bool(muted)),
                                    claims=frozenset({"muted"})),
            "mute" if muted else "unmute")

    def set_cell_value(self, row: int, col: int, value: int,
                       dec_hi: int = 0, dec_lo: int = 0) -> bool:
        """Commit what one patch point HOLDS. `ccRow`, `ccCol`, `ccMatVal`.

        The form the Haken Editor never uses — it drives the matrix through a
        selected cursor, which this instrument does not implement — and the one
        MEASURED on this Osmose on 2026-08-02: `BankA -> B1` went 0.2000 ->
        0.2001 -> 0.2000 and all 31 of the loaded preset's patch points were
        identical either side.

        THE MUTE TRAVELS WITH IT, always, and is carried over from what the
        cell already held. `haken.set_cell` states it as a following `ccMatOp`
        in both directions, because whether a bare `ccMatVal` clears the flag
        by itself is unmeasured — so a write that said nothing about the mute
        would inherit whatever the cell had, and a cell that came back muted
        when nobody asked for a mute reads as "the write did not land".

        `value` 0 is `matNC`, which is how a connection is REMOVED. It is the
        same message either way, so it is not a separate method; what makes it
        worth naming is that it is the one edit whose result the device cannot
        be asked to undo for us — see `clear_cell`.
        """
        held = self.cell_now(row, col)
        try:
            messages = haken.set_cell(int(row), int(col), int(value),
                                      muted=held.muted, dec_hi=int(dec_hi),
                                      dec_lo=int(dec_lo))
        except ValueError as error:
            log.error("%s", error)
            self.events.publish(PatchWrite(state="refused", note=str(error),
                                           pending=self._pending_now()))
            return False
        # BOTH FIELDS ARE CLAIMED, because `haken.set_cell` states both: the
        # value it was given and the mute it carried over. A write that made
        # itself total and then checked half of it would leave the untested
        # half free to be wrong in exactly the way the totality was for.
        intent = patch_points.CellIntent(
            cell=Cell(value=int(value), muted=held.muted,
                      dec_hi=int(dec_hi), dec_lo=int(dec_lo)),
            claims=frozenset({"value", "muted"}))
        return self._edit_cell(row, col, messages, intent,
                               patch_points.value_name(int(value), int(dec_hi),
                                                       int(dec_lo)))

    # ── The stash: WIP patches held in RAM ───────────────────────────────
    #
    # IT EXISTS BECAUSE THE INSTRUMENT HAS NO DELETE. Every user preset this
    # project could cause is permanent (read off the front panel 2026-08-04),
    # so "save it to keep it" is an expensive way to hold something you are
    # unsure about. A stash writes nothing to the instrument and nothing to
    # disk. See `core/stash.py` for the whole argument.

    def stash_push(self, stamp: str) -> int:
        """Park the patch as it stands. Sends NOTHING.

        `_ribbon` and not `cell_now` across the grid: the ribbon is the
        device's last word, which is what a stash should hold. Outstanding
        pending edits are deliberately NOT folded in — an entry is a patch the
        instrument has confirmed, and parking an unconfirmed guess would make
        the stash the only record of something that may never have landed.
        """
        entry = self._stash.push(self._ribbon, self._name or "unknown", stamp)
        self.events.publish(StashChanged(entries=self._stash.entries))
        return entry.count

    def stash_drop(self, index: int) -> bool:
        """Forget one entry. Sends nothing."""
        if self._stash.drop(index) is None:
            return False
        self.events.publish(StashChanged(entries=self._stash.entries))
        return True

    def _write_cells(self, wanted: dict[tuple[int, int], Cell]) -> bool:
        """Write each cell in `wanted`, in row-column order. True if all landed.

        Every write is an ordinary `set_cell_value`, so each one passes the
        same door as a finger on the grid. Returns False at the first refusal
        and sends nothing after it.
        """
        for (row, col), cell in sorted(wanted.items()):
            # THE FIRST REFUSAL STOPS THE RUN. `_edit_cell` refuses while a
            # recall is underway, and the rest of this loop would then be a
            # burst aimed at an instrument mid-preset-change — the one thing
            # this project never does.
            if not self.set_cell_value(row, col, cell.value,
                                       dec_hi=cell.dec_hi, dec_lo=cell.dec_lo):
                return False
        return True

    def stash_apply(self, index: int, *, take: bool = False) -> bool:
        """Write one stashed patch to the instrument, as a DIFF.

        `take` is POP: apply it and forget it. Without it this is LOAD, which
        leaves the entry in place.

        ONLY THE DIFFERENCES GO ON THE WIRE. A cell write is 4-6 messages sent
        blind, so a whole ~80-cell patch is ~400 messages during which a preset
        change could interleave — and every one of those is a message this
        protocol does not acknowledge. `Stash.difference` computes what must
        change, INCLUDING the removals: a cell the instrument holds and the
        entry does not is `ccMatVal` 0.

        EACH CELL GOES THROUGH `set_cell_value` AND SO THROUGH `_edit_cell`,
        which is the one door out — the recall gate, `note_user_send`, the
        expectation, the pending set and the debounced readback all apply
        unchanged. A stash apply is a run of ordinary edits, not a new path.
        """
        entry = self._stash.peek(index)
        if entry is None:
            return False
        wanted = self._stash.difference(entry, self._ribbon)
        if not wanted:
            log.info("stash: %s is already what the instrument holds",
                     entry.origin)
            if take:
                self.stash_drop(index)
            return True
        log.info("stash: applying %s (%d cells) — %d differ",
                 entry.origin, entry.count, len(wanted))
        landed = self._write_cells(wanted)
        if landed and take:
            self.stash_drop(index)
        return landed

    # ── Saved settings: capturing one ────────────────────────────────────
    #
    # A setting is what the OWNER changed about a preset, held as four maps
    # (`setting_state.SettingState`). Capturing it reads the engine's own
    # picture and sends NOTHING; applying one back is a run of the ordinary
    # edit calls, so every gate they already have still applies.

    def capture_setting(self) -> SettingState:
        """What this session holds, as a setting. Copies; sends nothing.

        KNOBS are the preset-scoped parameters only: the instrument-wide
        levels and preserve flags are not a property of any sound, and
        applying one would change every other preset too. A reading is kept at
        the resolution the engine HOLDS it at — `_publish_values` and
        `reconcile` have already widened a 14-bit macro, so `reading.value` is
        in the parameter's own domain and is not shifted again here.

        WHILE THE VALUES FACET IS STALE (a recall is waiting on the dump) the
        knobs are LEFT OUT, not copied: what `_values` holds then belongs to
        the preset just left, and a setting must never carry one preset's
        knobs into another's. `save_setting` is not the guard for that —
        whoever offers SAVE has to know the panel is not settled.

        CELLS are `cell_now` over the ribbon AND every pending address, which
        is what makes an unconfirmed edit part of the setting (the instrument
        acknowledges nothing, so the expectation is the only account of it).
        CONFIG is `_matrix_config` restricted to the ids the editor can write —
        the other 48 are the preset's own and are not ours to restore.
        """
        knobs: dict[str, int] = {}
        if not self._stale["values"]:
            for param_id, reading in self._values.items():
                try:
                    param = self._map.by_id(param_id)
                except KeyError:
                    continue
                if param.scope != "preset":
                    continue
                knobs[param_id] = int(reading.value)
        addresses = set(self._ribbon) | set(self._patch_expect)
        cells = {address: self.cell_now(*address) for address in sorted(addresses)}
        config = {pid: int(value)
                  for pid, value in self._matrix_config.items()
                  if pid in config_fields.EDITABLE_CONFIG_IDS}
        return SettingState(knobs=knobs, cells=cells, config=config,
                            formulas=deepcopy(self._formula_edits))

    def save_setting(self, name: str):
        """Capture and file a setting against the loaded preset's slot.

        THE SLOT IS THE ONE THE STAR USES: the loaded NAME looked up in the
        library, and only a PLACED row has an address (`wiring._locate` does
        the same lookup for `CurrentPreset.address`). A preset reached from
        the instrument's own front panel, or one the library has never seen,
        has none — and there is no second notion to fall back on, so SAVE is
        refused rather than filed against a guess.

        Returns the stored `SettingRow`, or None with a log line saying why.
        A BLANK NAME IS REFUSED HERE and not left to the store, which raises
        for it: a button must never be able to turn into an exception.
        """
        name = (name or "").strip()
        if not name:
            log.warning("setting not saved: it needs a name")
            return None
        # A RECALL STILL UNANSWERED MEANS THE PICTURE IS THE LAST PRESET'S.
        # The gate closes as the recall leaves and opens when its dump lands;
        # `values` and `ribbon` stay stale until that dump says otherwise. A
        # capture taken now would hold no knobs at all, and a setting that
        # looks saved and restores nothing is worse than a refused save.
        if (self._driver.recall_gate.closed or self._stale["values"]
                or self._stale["ribbon"]):
            log.warning("setting not saved: a preset is still loading")
            return None
        # ...AND A FRONT-PANEL CHANGE MOVES THE NAME WITHOUT EITHER. Its
        # announcement opens no gate that was closed and stales nothing, so
        # until its configuration lands the guards above all pass while the
        # knobs, cells and CONFIG are the previous preset's — and the slot
        # looked up below is the NEW one's. By name, as the applier compares:
        # a different preset sharing the name would slip past, and the slot
        # lookup is by name too.
        if not same_name(self._configured_name, self._name):
            log.warning("setting not saved: %r has not finished loading",
                        self._name)
            return None
        try:
            row = self._store.get(self._name) if self._name else None
        except Exception as error:  # noqa: BLE001 — as `set_favourite`, below
            log.error("setting not saved: could not look up %r: %s",
                      self._name, error)
            return None
        if row is None or not row.placed:
            log.warning("setting not saved: %r has no slot in the library",
                        self._name)
            return None
        state = self.capture_setting().to_json()
        try:
            saved = self._store.save_setting(row.bank, row.program, name, state)
        except Exception as error:  # noqa: BLE001 — a store that will not
            # write must never stop the panel working; the owner is told.
            log.error("could not save setting %r: %s", name, error)
            return None
        if saved is None:
            log.warning("setting not saved: bank %d program %d is not in the "
                        "library", row.bank, row.program)
            return None
        log.info("saved setting %r against bank %d program %d", saved.name,
                 saved.bank, saved.program)
        self.events.publish(LibraryChanged())
        return saved

    # ── Saved settings: applying one ─────────────────────────────────────

    def recall_setting(self, setting_id: int) -> bool:
        """Recall a setting's preset, and arm the applier that follows it.

        Returns whether the recall went out. NOTHING OF THE SETTING IS SENT
        HERE: the applier waits for this recall's own configuration dump
        (`_apply_dump`) and only then sends what differs, through the
        ordinary edit calls. See `core/setting_apply.py`.
        """
        try:
            row = self._store.setting(int(setting_id))
            preset = (self._store.at(row.bank, row.program)
                      if row is not None else None)
        except Exception as error:  # noqa: BLE001 — as `save_setting`
            log.error("setting %s not recalled: %s", setting_id, error)
            return False
        if row is None or preset is None:
            log.warning("setting %s not recalled: it, or its preset, is not "
                        "in the library", setting_id)
            return False
        try:
            state = SettingState.from_json(row.state)
        except (ValueError, TypeError, KeyError) as error:
            log.error("setting %r not recalled: cannot read it: %s",
                      row.name, error)
            return False
        if self._conversation.mode is Mode.SCANNING:
            log.warning("setting %r not recalled: a scan owns the instrument",
                        row.name)
            return False
        # THE RECALL'S HORIZON, read before it goes out exactly as `recall()`
        # reads its own: a capture already open now describes the moment
        # before this recall, whatever preset it names.
        horizon = self._collector.current_capture_id
        self.recall(row.bank, row.program)
        self._applier = Applier(state, row.name, preset.name, self._now,
                                horizon=horizon)
        log.info("setting %r: recalled bank %d program %d — waiting for its "
                 "configuration", row.name, row.bank, row.program)
        self.events.publish(SettingApply(state="waiting", name=row.name))
        return True

    def _pump_setting(self, now: float) -> None:
        """One step of the applier, and the event if it changed state.

        THE PHASE IS READ BEFORE THE STEP, because the step is what flips it —
        asked afterwards, the tick it finished would go unreported.

        A step still DEFERRED behind a patch build is left to that deferral:
        the periodic task must not run the first phase ahead of it.
        """
        applier = self._applier
        if applier is None or applier.finished:
            return
        if self._scheduler.deferred("setting-apply"):
            return
        was = applier.phase
        applier.step(self, now)
        if applier.phase != was:
            self._setting_moved(applier)

    def _abort_setting(self, note: str) -> None:
        applier = self._applier
        if applier is None:
            return
        if applier.finished:
            # A run that reached DONE can still have knobs in the queue — the
            # flush held them behind a capture — and they are aimed at the
            # preset this is leaving just the same.
            self._drop_setting_queue()
            return
        applier.abort(note)
        self._setting_moved(applier)

    def _drop_setting_queue(self) -> None:
        """Take back what the applier queued and the driver has not yet sent.

        A knob held in the driver's queue — a poke the flush kept back while
        a capture was open, or anything queued while the driver was silent —
        would otherwise go out on the next flush the gate allows, into the
        preset loaded BY THEN: one preset's setting reaching another. Only an
        entry still at the value the applier queued is taken: one a finger
        has since overwritten is the person's, not the setting's.
        """
        applier = self._applier
        if applier is None or not applier.queued:
            return
        pending = self._driver.pending
        self._driver.discard([pid for pid, value in applier.queued.items()
                              if pid in pending and pending[pid][1] == value])
        applier.queued.clear()

    def _setting_moved(self, applier: Applier) -> None:
        """Say a finished run. `applying` is said where the dump starts it."""
        if applier.phase == DONE:
            log.info("setting %r applied", applier.name)
            self.events.publish(SettingApply(state="done", name=applier.name))
        elif applier.phase == ABORTED:
            self._drop_setting_queue()
            self.events.publish(SettingApply(state="aborted",
                                             name=applier.name,
                                             note=applier.note))

    def clear_cell(self, row: int, col: int) -> bool:
        """Remove a connection: `ccMatVal` 0, `matNC`.

        A NAME FOR A CASE, not a second mechanism — it is `set_cell_value(0)`,
        and it exists because the case is worth being able to find.

        MEASURED 2026-08-03: `ccMatVal` 0 took `'smooth operator'` from 39
        cells back to 38 with ZERO differing from the baseline, and a recall
        confirmed it.

        WHAT MADE THAT RUN POSSIBLE is worth keeping, because it is a shape
        rather than a fact: `commit` stopped short of an empty cell because
        removal IS `ccMatVal` 0, so a run that undid itself with the message
        under test could not tell a failure from a clean run. The
        already-measured *a recall discards a matrix edit* broke the circle.
        """
        return self.set_cell_value(row, col, 0)

    def nudge_cell(self, row: int, col: int, step: int) -> bool:
        """Step one patch point by one, `ccTask` 88/89. Measured 2026-08-02.

        WHAT IT BECOMES IS THE DEVICE'S ARITHMETIC, so unlike every other edit
        here the intent cannot be computed — the firmware decides what "one
        step" means for the class the cell is in, and the only measurement is a
        fractional constant moving by 1/100. So the expectation recorded is the
        cell UNCHANGED, which is deliberately the wrong answer in a stated
        direction: a readback then reports `disagreed` and names the cell,
        which is the honest outcome for an edit whose result nothing here can
        predict. A confident wrong prediction would report `confirmed` against
        a value nobody checked.
        """
        try:
            messages = haken.nudge_cell_at(int(row), int(col), int(step))
        except ValueError as error:
            log.error("%s", error)
            self.events.publish(PatchWrite(state="refused", note=str(error),
                                           pending=self._pending_now()))
            return False
        return self._edit_cell(
            row, col, messages,
            patch_points.stepped(self.cell_now(row, col), int(step)),
            "step up" if step > 0 else "step down")

    def _patch_readback_due(self, _now: float) -> None:
        """The debounced readback. Armed by `_edit_cell`, re-armed by each one.

        IT ASKS THE SAME QUESTION `verify_patch` DOES, and goes through the
        same door, so there is one comparison and one set of words on the
        panel. What differs is who asked: this fires because somebody stopped
        editing, and the button fires because somebody wants to know now.

        IT DEFERS RATHER THAN GIVING UP when the moment is wrong. A dump
        already arriving will answer this question anyway; a recall in flight
        means the gate is shut and the whole expectation is about to be dropped
        by `_publish_identity`, which is the correct outcome and not this
        function's to force.
        """
        if not self._patch_expect:
            return
        if self._collector.collecting or self._driver.recall_gate.closed:
            self._scheduler.arm("patch-readback", self._now + PATCH_READBACK_S)
            return
        log.info("matrix readback — %d edit(s) unanswered %.0fs after the last",
                 len(self._patch_expect), PATCH_READBACK_S)
        self.verify_patch()

    def verify_patch(self) -> bool:
        """Read the whole configuration back and compare it. ~605 messages.

        THE ONLY CONFIRMATION AVAILABLE ON THIS INSTRUMENT. The protocol has
        exactly one acknowledgement — the device echoing `matHilite` after a
        `matSelPos` — and this Osmose does not implement it: measured
        2026-08-02, six seconds, both ports open, nothing ignored, panel
        stopped, `usb haken mode` at `2/3 note & matrix`, and no reply of any
        kind. So there is nothing cheaper to fall back to, and that is why this
        is a BUTTON: at ~1.4 s a write it cannot follow every touch.

        It goes through `resync`, which is the same request the idle poll makes
        — so nothing new is put on the wire, only a question asked sooner.
        """
        if not self._patch_expect:
            self.events.publish(PatchWrite(
                state="idle", note="nothing has been written to check"))
            return False
        self._verifying = True
        self.events.publish(PatchWrite(
            state="verifying", note="reading the whole configuration back…",
            pending=self._pending_now()))
        self.resync()
        return True

    def _judge_the_patch(self, cells: dict) -> None:
        """Did the device come back saying what we wrote?

        Called with every dump that carried the patch, and it answers only when
        a verify asked. DISAGREEMENT IS A FINDING RATHER THAN AN ERROR, and the
        note says which cell: the preserve flags mean a write can be accepted,
        read back correct, and reverted by the next preset load — which is a
        different fact again and the one `probe_preserve.py` exists for.

        IT COMPARES THE WHOLE CELL, and until 2026-08-03 it compared the mute
        alone. That was sufficient while the mute was the only thing writable
        and is a hole the moment it is not: a value commit that landed on the
        WRONG cell leaves the mute of the cell we aimed at exactly as it was,
        so a mute-only comparison reports `confirmed` by luck. The commit
        message that proved a `ccMatVal` lands says the same thing about the
        probe — *the whole-patch diff is the load-bearing part, not the cell.*

        THE EXPECTATION IS DROPPED EITHER WAY. It has been answered: keeping a
        disagreement outstanding would have the panel go on drawing an edit the
        device has just denied, which is precisely the reading the person at
        the panel now needs to see corrected.
        """
        if not self._verifying:
            return
        self._verifying = False
        wrong = []
        checked = 0
        for (row, col), intent in sorted(self._patch_expect.items()):
            if not intent.checked:
                continue
            checked += 1
            if not intent.agrees_with(cells.get((row, col))):
                wrong.append(f"{haken.row_name(row)}->{haken.col_name(col)}")
        unpredictable = len(self._patch_expect) - checked
        self._patch_expect.clear()
        self._scheduler.disarm("patch-readback")
        if wrong:
            log.warning("matrix verify DISAGREED on %s", ", ".join(wrong))
            self.events.publish(PatchWrite(
                state="disagreed",
                note="the device disagrees about " + ", ".join(wrong[:3]),
                pending=()))
            return
        # ...AND IT SAYS HOW MANY IT COULD NOT JUDGE. A step's result is the
        # device's arithmetic and unpredictable outside the one measured class,
        # so those points are READ BACK rather than confirmed — and a line
        # reading "confirmed — 3 points" while one of the three was never
        # compared is the kind of overclaim this panel exists not to make.
        log.info("matrix verify confirmed %d write(s), %d read back only",
                 checked, unpredictable)
        note = (f"confirmed against a full dump — {checked} point"
                f"{'' if checked == 1 else 's'}" if checked
                else "read back against a full dump")
        if unpredictable:
            note += (f"  ·  {unpredictable} step"
                     f"{'' if unpredictable == 1 else 's'} not predictable")
        self.events.publish(PatchWrite(state="confirmed", note=note, pending=()))

    # ── The formula READOUT: a cell says `formula E`, this says what E is ──
    #
    # THE READ PATH IS STILL PURELY A READ — `request_formula` and everything
    # under it puts no `ccStream` on the wire in any state, which is what
    # keeps the grid's FORMULA button and the MODULES drill-in exactly as
    # read-only as they have always been. This section said "no write path in
    # this file at all" until 2026-08-06; `write_formula` further down is the
    # one write now, reached only from the standalone FORMULAS view, and the
    # owner's spec-recorded decision (formula editor design §1.2) is that an
    # in-use formula may be written too — WARNED about on the face, never
    # refused. `probe_formula.py`'s own in-use refusal stands unchanged: the
    # decode research stays conservative even though the shipped editor is
    # not.
    #
    # ─── WHAT IT COSTS, AND FOR HOW LONG ───────────────────────────────────
    #
    # One `ccFormSel` plus one `configToMidi`, and the reply is a whole ~690
    # message dump — ~1.4 s, the same question VERIFY asks. `ccFormSel` is a
    # CURSOR the device holds, so every later dump in this preset carries
    # stream 19 too: +79 sData pairs, ~+587 bytes on each snapshot `_remember`
    # writes. That is bounded and self-clearing — the cursor does NOT survive a
    # recall (F1c), so the next preset change ends it — and it is the reason
    # nothing here parks the cursor on close: there is nothing to park it to
    # that is not itself a formula, and 0 reads back as 1 (q5).

    def request_formula(self, selector: int) -> bool:
        """Ask the device to describe ONE formula. Sends two messages, reads.

        `selector` is a formula NUMBER as a cell holds it: 1..22 are A..V and
        23..44 are A'..V', the same numbering `ccMatVal` uses and the one
        `ccFormCopy` anchors (`cpyA = 1 /*matA*/`). **0 is refused**, and not
        as a range check: the sweep that would have settled what 0 addresses
        ran it first with the cursor already at 1, so *"0 means 1"* and *"0 was
        ignored"* are the same observation and nothing may depend on either.
        """
        selector = int(selector)

        def refuse(note: str) -> bool:
            log.info("formula read refused: %s", note)
            self._publish_formula(FormulaRead(state="refused", note=note))
            return False

        if not 1 <= selector <= int(haken.CellValue.FORMULA_V_PRIME):
            return refuse(f"formula {selector} is not one of the "
                          f"{int(haken.CellValue.FORMULA_V_PRIME)} a cell can "
                          f"name")
        if self._conversation.mode is Mode.SCANNING:
            # A SCAN OWNS THE INSTRUMENT — 640 recalls, each provoking a dump
            # nobody asked for, and this would put a cursor in the middle of
            # them and then wait for an answer that is somebody else's.
            return refuse("a scan owns the instrument")
        if not self._driver.connected:
            return refuse("the instrument is not there")
        if self._driver.recall_gate.closed:
            # NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY.
            return refuse("a preset is loading — try again")
        if self._collector.collecting:
            # NEVER READ WHILE COLLECTING, and here the rule bites harder than
            # usual: the dump already arriving was asked for BEFORE this
            # selector was set, so it cannot carry the block — the request
            # would be answered by silence and give up on the backstop. A
            # refusal that says so is one tap to retry; the poll is two
            # minutes apart and a dump is ~1.4 s, so the window is small.
            return refuse("the device is mid-dump — try again")

        if not self._driver.send([haken.control(haken.CC.FORM_SEL, selector,
                                                channel=haken.CH_CONFIG)]):
            return refuse("nothing left the port")

        self._touch(self._now)
        self._formula_wanted = selector
        self._scheduler.arm("formula-backstop", self._now + FORMULA_PATIENCE_S)
        log.info("formula %s — selector sent, asking for the configuration",
                 patch_points.value_name(selector))
        self._publish_formula(FormulaRead(
            state="reading", selector=selector,
            note=f"reading {patch_points.value_name(selector)} — "
                 f"a whole configuration, about 1.4s"))
        # THE SELECTOR FIRST, THE REQUEST SECOND, and never the other way
        # round: `ccFormSel` is what makes the answer carry stream 19 at all.
        # Through `resync` so the request goes out the one way requests go
        # out — the collector's capture, the conversation's wait and the
        # reading indicator all come with it, exactly as VERIFY gets them.
        self.resync()
        return True

    def _note_formula(self, dump: Dump) -> None:
        """A dump arrived. Does it describe the formula that was asked for?

        ATTRIBUTED BY THE DEVICE'S OWN ECHO, never by what we asked. `ccFormSel`
        arrives on channel 16 in the message immediately before stream 19
        opens, and `Dump.formulas` is keyed by it — so a block reaching this
        readout is one the instrument SAID was that formula. A dump carrying a
        different selector (a leftover cursor, somebody's front-panel change)
        is not an answer and is not treated as one: the wait stands and the
        backstop decides when to give up.
        """
        wanted = self._formula_wanted
        if wanted is None:
            return
        block = dump.formulas.get(wanted)
        if not block:
            return
        self._formula_wanted = None
        self._scheduler.disarm("formula-backstop")
        macros = formula_macros(block)
        config = formula_config(block)
        log.info("formula %s: %d ids, macros %s",
                 patch_points.value_name(wanted), len(block),
                 ", ".join(f"{axis}={matrix_names.macro_label(n)}"
                           for axis, n in macros.items()) or "none reported")
        self._publish_formula(FormulaRead(
            state="read", selector=wanted, macros=dict(macros),
            ids=len(block), config=dict(config)))

    def _formula_expired(self, _now: float) -> None:
        """The dump never carried the block. Say so; do not ask again.

        A RETRY WOULD BE A SECOND ~690-MESSAGE DUMP FOR A READOUT NOBODY IS
        WAITING ON — the panel may not even be on this view any more — and the
        button is right there. What must not happen is READ FORMULA staying lit
        for the session, which is the indicator that lies once.
        """
        if self._formula_wanted is None:
            return
        selector, self._formula_wanted = self._formula_wanted, None
        log.warning("formula %s: no dump carried it within %.0fs",
                    patch_points.value_name(selector), FORMULA_PATIENCE_S)
        self._publish_formula(FormulaRead(
            state="unanswered", selector=selector,
            note="the instrument did not describe it — ask again"))

    def _publish_formula(self, formula: FormulaRead) -> None:
        """ONE emission saying the WHOLE state, never a mark and an unmark.

        `Stale`'s rule, at the granularity this readout has: marking everything
        unknown and then filling it in emits twice, and the panel blinks
        through a state that was never true. Every field of the event is
        restated every time, so what is on screen is one statement.
        """
        if formula == self._formula:
            return
        self._formula = formula
        self.events.publish(formula)

    # ── ...AND, SINCE 2026-08-06, THE ONE WRITE — the FORMULAS editor's ────
    #
    # The read-only note at the top of this section stood while every formula
    # the panel could reach was one a cell NAMES. Part B of
    # docs/superpowers/specs/archive/2026-08-06-formula-editor-design.md added a
    # standalone FORMULAS view that reaches all forty-four, and the owner's
    # explicit, spec-recorded decision (§1.2) is that an in-use formula may be
    # written too — WARNED about on the face, never refused here. The wire
    # mechanism is exactly the poke `probe_formula.py` measured (F4, 2026-08-04):
    # one `ccStream 19`, one `sData(id, value)` pair, moving exactly the id it
    # names. A recall is the only undo, and `recall()` below drops the held
    # block after one so the panel cannot keep describing a state the
    # instrument no longer holds.

    def write_formula(self, selector: int, poke_id: int, value: int) -> bool:
        """Poke ONE id of ONE formula. Sends two messages, acknowledged never.

        THE HELD BLOCK IS THE ADDRESS CHECK. A stream-19 poke lands on
        whichever formula the device's own `ccFormSel` cursor holds, the
        cursor cannot be read back, and this instrument answers no selection
        handshake — so the only honest claim that a poke will land on
        `selector` is that WE set the cursor there and have its echo in hand:
        a held read whose selector matches. Anything less is refused, which
        makes "read it first" the required order rather than a convention.
        """
        selector, poke_id, value = int(selector), int(poke_id), int(value)

        def refuse(note: str) -> bool:
            log.info("formula write refused: %s", note)
            self.events.publish(FormulaWrite(state="refused",
                                             selector=selector,
                                             poke_id=poke_id, note=note))
            return False

        if not 1 <= selector <= int(haken.CellValue.FORMULA_V_PRIME):
            return refuse(f"formula {selector} is not one of the "
                          f"{int(haken.CellValue.FORMULA_V_PRIME)} a cell "
                          f"can name")
        if poke_id not in patch_points.EDITABLE_FORMULA_POKE_IDS:
            # An id outside the decoded set is one the read path could never
            # draw back — `idBlMacForm`'s formula half included, by design.
            return refuse(f"id {poke_id} is not among the decoded, editable "
                          f"formula ids")
        if not (self._formula.state == "read"
                and self._formula.selector == selector):
            return refuse(f"the block for {patch_points.value_name(selector)} "
                          f"is not in hand — read it first, so the cursor is "
                          f"known to be there")
        if self._conversation.mode is Mode.SCANNING:
            return refuse("a scan owns the instrument")
        if not self._driver.connected:
            return refuse("the instrument is not there")
        if self._driver.recall_gate.closed:
            # NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY.
            return refuse("a preset is loading — try again")
        try:
            messages = haken.poke(haken.Stream.FORM_POKE, poke_id, value)
        except ValueError as error:
            return refuse(str(error))
        if not self._driver.send(messages):
            return refuse("nothing left the port")

        self._touch(self._now)
        # The cached snapshot stops meaning "as this preset LOADS" — the same
        # step every matrix edit takes, for the same reason.
        self._conversation.note_user_send()
        self._formula_written = True
        self._formula_edits.setdefault(selector, {})[poke_id] = value
        label = patch_points.FORMULA_FIELD_LABELS.get(poke_id, f"id {poke_id}")
        log.info("formula %s: %s (id %d) <- %d — sent, unconfirmed",
                 patch_points.value_name(selector), label, poke_id, value)
        # AN UNCONFIRMED EDIT MUST BE DRAWN — the instrument acknowledges
        # nothing, so between the tap and any re-read the only account of
        # what the id now holds is what was asked for. The held block is
        # republished with the poked id folded in; a re-read replaces it
        # wholesale, and an unsolicited dump never touches it
        # (`_note_formula` takes answers only while one is wanted).
        macros = dict(self._formula.macros)
        config = dict(self._formula.config)
        if poke_id in matrix_names.FORMULA_XYZ_MACRO_IDS:
            axis = FORMULA_MACRO_AXES[
                matrix_names.FORMULA_XYZ_MACRO_IDS.index(poke_id)]
            macros[axis] = value
        else:
            key = next(k for k, pid in FORMULA_CONFIG_IDS.items()
                       if pid == poke_id)
            config[key] = value
        self._publish_formula(FormulaRead(
            state="read", selector=selector, macros=macros,
            ids=self._formula.ids, config=config))
        self.events.publish(FormulaWrite(
            state="sent", selector=selector, poke_id=poke_id,
            note=f"{label} sent — the Osmose acknowledges nothing; "
                 f"a recall is the undo"))
        return True

    # ── ...AND THE CONFIG EDITOR'S OWN WRITE, 2026-08-09 — INERT BY GATE ───
    #
    # `write_formula`'s twin one stream over, with one difference that decides
    # everything: stream-19 pokes were MEASURED (probe_formula.py F4,
    # 2026-08-04) before `write_formula` was built, and NO stream-20 poke to
    # any of the CONFIG editor's 24 ids ever has been. So this path carries a
    # gate `write_formula` never needed — `config_fields.
    # CONFIG_WRITES_VERIFIED`, checked FIRST, ahead of every other refusal —
    # and while that constant is False (which it is, and must stay until
    # `scripts/probe_config_params.py` runs clean on the real
    # instrument) every call refuses and NOTHING here can reach the wire.

    def write_config_field(self, poke_id: int, value: int) -> bool:
        """Poke ONE stream-20 CONFIG id. Refused outright until verified.

        No cursor and no held-block address check, unlike `write_formula`:
        stream 20 is the machine's own single configuration block, not one
        of forty-four addressed by a cursor, so the poke names its target
        completely by itself. What replaces the address check is the GATE —
        the refusal that exists because a value being readable in a dump
        does not mean it is pokeable, and nobody has measured these.
        """
        poke_id, value = int(poke_id), int(value)

        def refuse(note: str) -> bool:
            log.info("config write refused: %s", note)
            self.events.publish(ConfigWrite(state="refused", poke_id=poke_id,
                                            value=value, note=note))
            return False

        if not config_fields.CONFIG_WRITES_VERIFIED:
            # THE GATE, and it is deliberately the FIRST check: while it is
            # shut no other branch of this function can be reached, so no
            # combination of state can put an unverified poke on the wire.
            return refuse(
                "config writes are not verified on this hardware — "
                "scripts/probe_config_params.py must run clean on "
                "the real instrument first; the gate is "
                "config_fields.CONFIG_WRITES_VERIFIED")
        if poke_id not in config_fields.EDITABLE_CONFIG_IDS:
            return refuse(f"id {poke_id} is not among the 24 editable "
                          f"CONFIG ids")
        if not 0 <= value <= 127:
            return refuse(f"value {value} does not fit an sData byte")
        if self._conversation.mode is Mode.SCANNING:
            return refuse("a scan owns the instrument")
        if not self._driver.connected:
            return refuse("the instrument is not there")
        if self._driver.recall_gate.closed:
            # NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY.
            return refuse("a preset is loading — try again")
        messages = haken.poke(haken.Stream.MAT_POKE, poke_id, value)
        if not self._driver.send(messages):
            return refuse("nothing left the port")

        self._touch(self._now)
        # The cached snapshot stops meaning "as this preset LOADS" — the
        # same step every matrix edit takes, for the same reason.
        self._conversation.note_user_send()
        label = matrix_names.matrix_name(poke_id)
        log.info("config: %s (id %d) <- %d — sent, unconfirmed",
                 label, poke_id, value)
        # AN UNCONFIRMED EDIT MUST BE DRAWN — the instrument acknowledges
        # nothing, so between the tap and any re-read the only account of
        # what the id now holds is what was asked for. The poke folds into
        # the held raw block and the patch republishes through the SAME
        # `matrix_facets` builder `patch_from_dump` uses, so the band, the
        # editor and a fresh dump can never render the same block two ways.
        self._matrix_config[poke_id] = value
        self._patch = {**self._patch, **matrix_facets(self._matrix_config)}
        self._follow_transpose()
        self.events.publish(PatchDetail(patch=self._patch))
        self.events.publish(ConfigWrite(
            state="sent", poke_id=poke_id, value=value,
            note=f"{label} sent — the Osmose acknowledges nothing; "
                 f"a recall is the expected undo"))
        return True

    def set_browsing(self, browsing: bool) -> None:
        self._browsing = bool(browsing)

    # ── The outbound hold: `midi.pause`, and the control socket's `yield` ──

    def set_outbound_paused(self, paused: bool) -> None:
        """Stop, or resume, everything this app sends. Hearing is unaffected.

        THE PANEL IS STILL A LIVE MIRROR WHILE THIS IS ON. The instrument
        goes on talking, the collector goes on collecting and every model
        goes on being written — what stops is US. That is exactly what the
        control socket's `yield` mode means, and `midi.pause` is the same
        mechanism reached by a verb rather than at a handshake (§9.1 of the
        design, settled by writing them).

        NOTHING IS DISCARDED. `Driver.tick` keeps its queue while held, so
        resuming releases what was asked for during the pause rather than
        losing a session's worth of knob movements. The clock pulse is the
        one exception and drops, for the reason it drops through a recall.

        Said at INFO, both ways. A synthesiser that has stopped answering the
        panel is the loudest possible symptom of a mechanism nobody can see,
        and the log is the only durable account of when it started.
        """
        paused = bool(paused)
        if paused == self._driver.outbound_hold.held:
            return
        if paused:
            self._driver.outbound_hold.hold()
            log.info("outbound hold ON — nothing will be sent to the "
                     "instrument until it is released")
        else:
            self._driver.outbound_hold.release()
            log.info("outbound hold OFF — %d queued change(s) will go out on "
                     "the next flush", len(self._driver.pending))

    # ── The MIDI proxy: `midi.send`, docs/superpowers/specs/archive/2026-08-05- ────
    # ── midi-proxy-design.md §3 ──────────────────────────────────────────

    def send_raw(self, messages: list, *, port: str = "haken") -> int:
        """A BATCH of already-encoded messages, through the exact same gate
        a local hardware transport already goes through — `self._driver.send`
        is the identical call `_flush_pending`/the clock pulse already make,
        so `RecallGate` and `router.py`'s CC 117/114 refusal both apply
        per-message inside that one call, unchanged. The control socket's
        `midi.send` handler is the one caller and is one more caller of this
        path, never a parallel one.

        `honour_hold=False`, DELIBERATELY: `OutboundHold` is what a
        `midi.subscribe` connection closes on ITSELF as its `yield` claim
        (`set_outbound_paused(True)`, above), and this IS that connection's
        own sending path. Found live against real hardware, 2026-08-05 — "
        picking a patch didn't get sent to the synth" — a proxied recall
        closed the hold and then asked the very same hold whether its own
        traffic could leave, and every message was silently swallowed.
        `RecallGate` gets no such exemption: it is hardware safety, not a
        sender/local distinction, and applies to this call exactly as it
        does to every other.

        `port` exists because the wire protocol names one; only `"haken"` is
        ever valid — the play port takes no MIDI in at all, measured and
        restated in the proxy design doc.
        """
        if port != "haken":
            raise ValueError(
                f"the play port takes no MIDI in — {port!r} refused")
        decoded = [from_wire(raw) for raw in messages]
        return self._driver.send(decoded, honour_hold=False)

    @property
    def outbound_paused(self) -> bool:
        return self._driver.outbound_hold.held

    @property
    def queued_changes(self) -> int:
        """How many parameter changes are waiting for a flush.

        Nought nearly always — the queue drains on the very next tick. It is
        worth reporting for exactly one reason: it is what `midi.resume` says
        it released, and "released 0" and "released 14" are the difference
        between a pause nobody used and one somebody twiddled through.
        """
        return len(self._driver.pending)

    def set_favourite(self, bank: int, program: int, on: bool) -> None:
        """The one write that is not an observation: nobody told us this."""
        try:
            self._store.set_favourite(bank, program, on)
        except Exception as error:  # noqa: BLE001 — see below
            # THE STAR IS THE ONE FIELD THE DEVICE HAS NO COPY OF, so a failure
            # here loses it for good — but a store that will not write must
            # still never stop the panel working.
            log.error("could not move the star: %s", error)
            return
        self.events.publish(LibraryChanged())

    @property
    def store(self) -> PresetDatabase:
        return self._store

    @property
    def keys_received(self) -> int:
        """How many PERFORMANCE messages have arrived, on ANY port, ever.

        Only ever compared against its own previous value — `core/idle.py` polls
        it to tell "somebody is playing" from "nobody has touched anything".

        BOTH PORTS, AND BY MESSAGE TYPE RATHER THAN BY PORT. Which port the
        keyboard reaches us on is a SETTING ON THE INSTRUMENT (`usb haken
        mode`), so naming a port here bakes in an assumption about a menu — and
        counting every message would be useless on the Haken port anyway, since
        the idle poll fetches ~650 of them every ten seconds and the panel would
        never dim at all.
        """
        return sum(getattr(t, "performance", 0) or 0
                   for t in (self._router.get(HAKEN), self._router.get(KEYS))
                   if t is not None)

    def describe(self) -> str:
        """The port, and — once the device has said — which instrument is on it.

        THE FIRMWARE IS EMPTY AT STARTUP AND THAT IS NOT A FAULT. This is what
        the banner prints, and the banner is printed before the timers start,
        so no dump has been collected yet. The Osmose answers no discovery
        request, so there is nothing to ask; the identity arrives with the
        first config dump about a second and a half later and `_note_identity`
        logs it then. The banner says so rather than leaving a blank, because
        "the version is missing" and "the version has not been stated yet" look
        identical and only one of them is worth investigating.
        """
        if self._driver.connected:
            said = self._identity or ("firmware not yet stated — it arrives "
                                      "with the first dump")
            return f"connected to {self._driver.port_name}, {said}"
        transport = self._router.get(HAKEN)
        reason = getattr(transport, "last_error", None) or "no device"
        return f"not connected ({reason})"

    # ── The MIDI ring ────────────────────────────────────────────────────
    #
    # THE RING IS FILLED A LAYER DOWN AND WRITTEN OUT FROM HERE, because this
    # is the only object that knows when something has gone wrong. The ring
    # itself holds hours; what it does not survive is the process, and the
    # process is re-execed by every `--reload` deploy.

    @property
    def ring(self):
        """The `wire.ring.Ring`, or None when the shell built none.

        THE DOOR FOR A LIVE VIEW as well as for a dump. `ring.cursor` is one
        integer to remember, `ring.since(cursor)` is what to ask on the next
        frame, `ring.tail(n, port=..., channels=...)` is a first fill, and each
        `Event` carries `.stamp`, `.arrow` and `.text` already readable. The
        rate is the design problem for whoever draws it — idle traffic alone is
        ~65 messages a second — so the filters exist and are a scan rather than
        a decode; see `wire/ring.py` § reading it back for a live view.
        """
        return self._ring

    def ring_report(self) -> str:
        """One line about what the ring is holding. For the banner and the log."""
        if self._ring is None:
            return "midi ring: off"
        return f"midi ring: {self._ring.stats().describe()}"

    def dump_ring(self, reason: str = "asked for", *,
                  directory: Path | None = None) -> Path | None:
        """Write the ring out. Returns the path, or None if there is no ring.

        NEVER RAISES. This is the diagnostic path, and a diagnostic that can
        take the panel down with it is worse than no diagnostic — the whole
        appliance is one X session and an unhandled exception is a black
        screen. A full disk, a read-only card and a directory somebody deleted
        are all real, and all of them end here as a warning.
        """
        if self._ring is None:
            return None
        from ..wire import ring as ring_module

        where = directory if directory is not None else ring_module.dump_dir()
        try:
            path = self._ring.dump(where, reason=reason)
        except Exception as exc:            # noqa: BLE001 — see the docstring
            log.warning("could not write the midi ring to %s: %s", where, exc)
            return None
        log.warning("midi ring written to %s (%s) — %s",
                    path, self._ring.stats().describe(), reason)
        return path

    def _alarm(self, reason: str) -> None:
        """Something happened that is worth having the last few hours for.

        ─── WHY THIS IS AUTOMATIC ───────────────────────────────────────────

        The ring exists because the owner crashed the instrument and asked
        whether it says anything as it dies. If writing one out needs somebody
        to remember, then the FIRST crash after this ships produces nothing —
        and the deploy that follows the crash re-execs the process and takes
        the ring with it. An in-memory buffer nobody wrote out is a buffer
        that was never worth having.

        ─── AND WHY IT IS THIS NARROW ───────────────────────────────────────

        Three triggers, and each is a BACKSTOP — a thing that fires when the
        instrument has stopped behaving:

          the recall gate expired    we sent a recall and nothing came back in
                                     three seconds. This is the documented
                                     crash's own signature.
          the sync backstop gave up  the device went quiet mid-load and did not
                                     answer a second ask either.
          the identity changed       the firmware string moved under a live
                                     connection, which for one instrument on
                                     one cable means it REBOOTED.

        `_report_storm` is deliberately NOT one of them: dumping faster than
        we can use is a real fault and it is a fault of PACE rather than of
        health, it has been seen in ordinary operation, and the ring would be
        full of exactly the dumps the warning is already counting.

        ─── AND WHAT KEEPS IT OFF THE SD CARD ───────────────────────────────

        A scan is 640 recalls back to back and a slow one trips the gate
        backstop legitimately, so a scan writes nothing. Beyond that:
        `RING_DUMP_COOLDOWN_S` between dumps, `RING_DUMPS_PER_SESSION` in
        total, and `ring_module.prune` keeps `RING_KEEP` files. Nothing here
        writes when the ring is empty either — a dump of nothing is a file
        somebody has to open to find out it says nothing.
        """
        if self._ring is None or not self._ring.messages:
            return
        if self._conversation.mode is Mode.SCANNING:
            return
        if self._ring_dumps >= RING_DUMPS_PER_SESSION:
            return
        if (self._ring_dumped_at is not None
                and self._now - self._ring_dumped_at < RING_DUMP_COOLDOWN_S):
            return
        # THE BUDGET IS SPENT WHETHER OR NOT THE WRITE SUCCEEDED. A read-only
        # card would otherwise make every future alarm try again, which is a
        # warning line per recall for the rest of the session — the flood the
        # cooldown exists to prevent, arriving through the failure path.
        self._ring_dumps += 1
        self._ring_dumped_at = self._now
        self.dump_ring(reason)

    # ── The clock master ─────────────────────────────────────────────────
    # The arpeggiator itself is unreachable — pattern, division, gate, octave
    # and swing all live on the Osmose mainboard, outside the EaganMatrix. What
    # Expressive E document is syncing the arp to external MIDI clock, so tempo
    # IS reachable, and that is what this drives.

    def set_tempo(self, bpm: float) -> None:
        """SETTING A TEMPO STARTS THE CLOCK, because otherwise it cannot reach
        the instrument at all.

        There is no tempo message in MIDI — tempo IS the rate of the pulse train
        — so a tempo nobody is sending is a number on this panel and nothing on
        the wire, which is precisely what "I changed it to 107 and it did not go
        to the Osmose" was. While the clock IS running a new tempo takes effect
        on the next pulse with nothing further to do, so this only ever starts
        from a standing stop. The transport button still stops it.
        """
        self.clock.set_bpm(bpm)
        if not self.clock.running:
            log.info("tempo set while stopped — starting the clock so it can "
                     "reach the instrument")
            self.set_clock_running(True)
            return          # set_clock_running publishes bpm and running together
        log.debug("tempo set to %.1f BPM — sending", self.clock.bpm)
        self._publish_clock(bpm=self.clock.bpm)

    def set_clock_running(self, running: bool) -> None:
        if running:
            # START (0xFA) FIRST, AND IT WAS MISSING. A device following an
            # external clock does not begin because pulses appear; it begins on
            # Start and then ADVANCES on each pulse. v1 sent a perfect 24-PPQN
            # train and never told anything to run — and it DID send Stop on
            # halt, so after the first time the transport was toggled off the
            # instrument was parked in a stopped state that no number of clocks
            # would lift.
            self._driver.send([haken.realtime("start")])
            self.clock.start(self._now)
            self._pulses_sent = 0
            # The other half of the answer, and it is NOT ours to set: the
            # Osmose only follows an external clock when its own `ext clock
            # source` menu says to, and that menu is on the mainboard — Tier C,
            # unreachable over the protocol at any price. So the surface can be
            # sending a perfect pulse train into an instrument that is ignoring
            # it, and this line is the only place that will ever say so.
            log.info("clock started at %.1f BPM — the Osmose follows this only "
                     "if its `ext clock source` menu is set; that setting is "
                     "not reachable over MIDI", self.clock.bpm)
        else:
            self.clock.stop()
            # Leaving the arp mid-phrase is worse than silence; ask it to stop.
            self._driver.send([haken.realtime("stop")])
            log.info("clock stopped after %d pulses", self._pulses_sent)
        # BOTH, IN ONE PUBLICATION. The transport can be started by setting a
        # tempo as well as by the button, so the readout and the running state
        # have to move together or the panel can show the old number against the
        # new state for a frame.
        self._publish_clock(bpm=self.clock.bpm, running=running)

    def tap(self) -> None:
        if self.clock.tap(self._now) is not None:
            self._publish_clock(bpm=round(self.clock.bpm, 1))

    # ── The looper (§3's first rung, §4's stacking) ──────────────────────
    # docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md. Record,
    # then play back — one take at a time as of §3, ANY NUMBER of them at
    # once as of §4, remapped through `self._channel_pool` at note-on time.
    # A clock and a decoded event model are still explicitly deferred (§5,
    # §7) — this is bytes in, bytes out, filtered, and nothing more.
    #
    # `_players` (index -> `Player`) IS "THE CURRENTLY PLAYING SET". Four
    # commands unchanged in what they mean (`looper_record_toggle`,
    # `looper_select`, `looper_play`, `looper_stop`) plus one new one for
    # stacking (`looper_toggle_take`) all read as either membership tests or
    # mutations of that one dict — there is deliberately no second flag
    # anywhere recording "is something playing"; `bool(self._players)` IS
    # that question, asked fresh, the same discipline `Driver.silent` uses
    # for "may anything go out" rather than a cached boolean two call sites
    # could disagree about.

    def looper_record_toggle(self) -> None:
        """Start recording a new take, or finish the one in progress.

        REFUSED DURING A SCAN, like `recall()` — a scan owns the instrument,
        and a take recorded across 640 back-to-back preset changes would be
        640 recalls' worth of dumps rather than a performance.

        STARTING A RECORDING STOPS EVERY CURRENTLY PLAYING TAKE, not just
        one. Recording and stacked playback stay separate modes exactly as
        the first rung had them — §7 of the design leaves overdub (playing
        WHILE recording) explicitly unworked, so this is still the whole of
        it: begin a recording and every `Player` in `_players` stops first,
        silencing whatever it still had sounding and freeing its channel-pool
        reservations along the way (`Player.stop`, gated on `Driver.silent`
        exactly like every other outbound path — see `looper.py`'s header).

        THE TAKE IS STRIPPED HERE, ONCE, before it is ever stored — so a
        take sitting in `self._takes` waiting to be selected is already
        clean, and `Player.play`'s own defensive strip (see `looper.py`'s
        header) is insurance on top of this rather than the only pass.
        """
        if self._conversation.mode is Mode.SCANNING:
            log.warning("ignoring a looper record toggle: a scan owns the "
                        "instrument")
            return
        if self._recorder.recording:
            take = strip_forbidden(self._recorder.end(self._now))
            self._takes.append(take)
            self._selected_take = len(self._takes) - 1
            log.info("looper: take %d recorded — %d messages, %.2fs",
                     self._selected_take + 1, len(take), take.duration_s)
            self._publish_looper()
            return
        for player in self._players.values():
            player.stop(self._driver)
        self._players.clear()
        self._recorder.begin(self._now)
        log.info("looper: recording take %d", len(self._takes) + 1)
        self._publish_looper()

    def looper_select(self, index: int) -> None:
        """Arm a take — for playback, or just to show its onsets. Silently
        refused for an index that does not exist, the same as `ViewState.go`
        refusing a page the map does not declare: a stale index left over
        from a page built before a take existed must not throw.

        DOES NOT TOUCH THE PLAYING SET. Selecting only changes which take's
        onsets/position the transport is currently showing — `looper_play`
        or `looper_toggle_take` are what start something sounding.
        """
        if not 0 <= index < len(self._takes):
            return
        self._selected_take = index
        self._publish_looper()

    def looper_play(self) -> None:
        """(Re)play the SELECTED take from its beginning, alongside whatever
        else is already in the playing set.

        Refused while recording (nothing to play that is not still being
        written), during a scan, or with no take selected — three ways to be
        a no-op rather than three ways to raise. Unchanged in what it means
        since §3: it is not `looper_toggle_take(selected)` — pressing PLAY
        always restarts the selected take from 0, even if it was already
        playing, where a toggle would have stopped it. Both operate on the
        SAME `_players` dict, so a take started either way stacks with
        anything else already in it.
        """
        if self._conversation.mode is Mode.SCANNING:
            log.warning("ignoring a looper play: a scan owns the instrument")
            return
        if self._recorder.recording or self._selected_take is None:
            return
        index = self._selected_take
        player = self._players.get(index)
        if player is None:
            player = Player(self._channel_pool)
            self._players[index] = player
        # silences + releases + restarts
        player.play(self._driver, self._takes[index], self._now)
        self._publish_looper()

    def looper_toggle_take(self, index: int) -> None:
        """Stacking's own command: add `index` to the playing set if it is
        not already in it, or stop and remove it if it is. Silently refused
        for an out-of-range index or while recording — the same two guards
        `looper_play` states explicitly, folded into one condition here
        because neither is a scan-only refusal (a scan already blocks
        `looper_record_toggle` from ever starting one while a take could be
        toggled, so nothing here needs its own SCANNING check).

        TOUCHING A TAKE SELECTS IT — the tapped chip becomes the one the
        transport's onsets/position describe, the same "what you just
        touched is what you're now looking at" rule the matrix editor's own
        picker uses. This is a convenience, not new mechanism: it is exactly
        `looper_select(index)`'s own assignment, inlined.
        """
        if self._recorder.recording or not 0 <= index < len(self._takes):
            return
        if index in self._players:
            self._players[index].stop(self._driver)
            del self._players[index]
        else:
            player = Player(self._channel_pool)
            player.play(self._driver, self._takes[index], self._now)
            self._players[index] = player
        self._selected_take = index
        self._publish_looper()

    def looper_stop(self) -> None:
        """Stop EVERY currently playing take, or abandon an in-progress
        recording WITHOUT storing it — the "STOP" button doubling as cancel,
        the same as `set_clock_running(False)` doubling as the arp's own
        panic button. Extends the first rung's "stop the one player" to
        "stop all of them", which is the identical operation when there is
        only ever one."""
        if self._recorder.recording:
            self._recorder.end(self._now)          # discarded, never stored
            log.info("looper: recording cancelled")
        for player in self._players.values():
            player.stop(self._driver)
        self._players.clear()
        self._publish_looper()

    def _pump_looper(self, now: float) -> None:
        """One tick of playback, for EVERY take in `_players`. `looper-play`'s
        own `Task` — see `_register_tasks` for why its mode gating alone is
        "not during a scan", and `Player.pump` for the recall-gate/outbound-
        hold half, asked independently by each `Player` — stacking does not
        add a second gate, it re-runs the same one once per take (see
        `tests/test_looper.py`'s own re-proof of this).

        LIVE HANDS, READ ONCE A TICK. `Keyboard.voices()` is the cold path
        (`keyboard.py`'s own docstring) precisely so a per-tick snapshot like
        this one is cheap — one call, shared by every `Player.pump()` this
        tick, rather than each asking separately for what is by construction
        the same answer within one tick.

        REPUBLISHES EVERY TICK WHILE ACTIVE, UNLIKE EVERY OTHER `_publish_*`
        IN THIS FILE. Those report a semantic change; this one's whole job
        while recording or playing is a MOVING `position_s`, which differs
        from the previous tick's almost by construction — so "publish only
        on change" and "publish every tick" are the same rule here.

        `was_active` IS READ BEFORE ANY `pump()`, NOT AFTER. The tick on
        which a take finishes is the one where `pump()` itself flips that
        `Player.playing` from true to false — reading the flag only
        afterwards would see the NEW state and conclude nothing needs
        saying, which is exactly backwards: that is the one tick the
        surface most needs told, because it is the last chance to say "no
        longer playing" before the state goes quiet for good. A FINISHED
        `Player` IS PRUNED HERE, the only place one is: naturally (its own
        take ran out), by the recall gate never re-opening is NOT a finish
        (`playing` stays true, waiting), so pruning on `not player.playing`
        after `pump()` catches exactly the natural-completion case.
        """
        was_active = bool(self._players) or self._recorder.recording
        if self._players:
            live_channels = frozenset(
                voice.channel for voice in self._keyboard.voices())
            finished = []
            for index, player in self._players.items():
                player.pump(self._driver, now, live_channels)
                if not player.playing:
                    finished.append(index)
            for index in finished:
                del self._players[index]
        if was_active:
            self._publish_looper(now)

    def _looper_fields(self, now: float) -> dict:
        take = (self._takes[self._selected_take]
                if self._selected_take is not None else None)
        # POSITION/DURATION STILL DESCRIBE ONE TAKE, NOT THE WHOLE PLAYING
        # SET — the selected one, falling back to the recorder while
        # recording, exactly as §3 had it. Multiple simultaneous positions
        # is a UI question this rung does not attempt: the placeholder
        # transport (§6) shows one timeline, and `playing_takes` below is
        # what a stacking-aware surface reads instead.
        if self._recorder.recording:
            position = self._recorder.elapsed(now)
        elif self._selected_take in self._players:
            position = self._players[self._selected_take].position(now)
        else:
            position = 0.0
        return {
            "recording": self._recorder.recording,
            "playing": bool(self._players),
            "playing_takes": tuple(sorted(self._players)),
            "take_count": len(self._takes),
            "active_take": self._selected_take,
            "position_s": position,
            "duration_s": take.duration_s if take is not None else 0.0,
            "onsets": note_onsets(take) if take is not None else (),
        }

    def _publish_looper(self, now: float | None = None) -> None:
        state = LooperState(**self._looper_fields(self._now if now is None else now))
        if state == self._looper_state:
            return
        self._looper_state = state
        self.events.publish(state)

    # ── The scan the panel runs itself ───────────────────────────────────

    def begin_scan(self, mode: str) -> None:
        """Start a preset scan. EVERY REFUSAL SAYS SO.

        These used to return silently, so tapping the button did nothing at all
        and there was no way to tell a refusal from a dead control — which is
        exactly what happened while the standalone scanner held the lock.
        """
        def refuse(why: str) -> None:
            scan_log.warning("not starting: %s", why)
            self._publish_scan(blocked=why)

        if self._scanner is not None:
            return refuse("a scan is already running")
        if not self._driver.connected:
            return refuse("no device")
        if SCAN_LOCK.exists():
            return refuse("something else is driving the Osmose")
        if not self._store.trustworthy:
            return refuse("the preset database could not be opened")
        slots = slots_for(self._store, mode)
        if not slots:
            return refuse("nothing to scan in that range")

        # Claim the device for the same reason the script does, so the two can
        # never interleave configToMidi requests and corrupt both captures.
        try:
            SCAN_LOCK.write_text(f"{os.getpid()}\n")
        except OSError:
            pass

        # A SCAN OWNS THE INSTRUMENT from here: the mode is what stops the
        # flush, the idle poll and the clock, rather than four separate guards.
        self._conversation.scan_started()
        self._abort_setting("a scan started")
        # ...which cleared the read table too. A SCAN OWNS THE INSTRUMENT: the
        # sweep's `when` is NORMAL-only so nothing new goes out, and an echo
        # could not survive 640 recalls anyway.
        self._scheduler.disarm("read-backstop")
        self._sweep_queue.clear()
        # Zero, not -1: the publication below already reports slot 0, and a -1
        # would make the first pump republish the same numbers a frame later.
        self._scan_shown = 0
        self._scan_capture = None
        self._scan_callback = None
        self._scanner = Scanner(self._store)
        self._scanner.begin(slots, now=self._now)
        # Tell it what is loaded right now. An empty slot leaves the previous
        # preset in place, and without this the FIRST slot of the run would be
        # recorded as holding it.
        if self._last_dump is not None:
            self._scanner.seed(self._last_dump)
        self._publish_scan(mode=mode, blocked="")

    def cancel_scan(self) -> None:
        if self._scanner is not None:
            self._scanner.cancel()

    def _pump_scan(self, now: float) -> None:
        scanner = self._scanner
        if scanner is None:
            return
        scanner.pump(_ScanLink(self, now), now)
        # ONCE PER SLOT, NOT ONCE PER PUMP. This runs at frame rate and the ETA
        # is recomputed from the clock every time, so republishing made the
        # remaining time tick down continuously while nothing had happened — a
        # number that moves for its own sake reads as activity and is impossible
        # to take in. A scan advances about once every two seconds.
        if scanner.index != self._scan_shown:
            self._scan_shown = scanner.index
            self._publish_scan()
        if scanner.finished:
            self._scanner = None
            self._scan_capture = None
            self._scan_callback = None
            SCAN_LOCK.unlink(missing_ok=True)
            self._conversation.scan_finished()
            self.events.publish(LibraryChanged())
            self._publish_scan(running=False)

    def _report_storm(self, now: float) -> None:
        """Say out loud that dumps are being dropped — periodically, not per
        dump.

        A device got stuck emitting a complete config dump about once a second,
        34 in 30 seconds, where the design intends one per preset change. Every
        applied dump makes the whole detail bay re-read its model and
        re-animate, so the panel flickered continuously and it was reported as a
        HARDWARE FAULT. One line per dropped dump would be its own flood; the
        per-dump line is the decision's own reason, at debug.
        """
        dropped = self._conversation.take_dropped()
        if dropped:
            log.warning("device is dumping faster than we can use "
                        "(%d dropped in the last %ds) — ignoring the excess",
                        dropped, int(STORM_REPORT_S))

    # ── Publishing ───────────────────────────────────────────────────────
    # Every one of these reports a CHANGE and stays quiet when there is none.
    # That is what makes a right prediction cost one movement of the knobs
    # instead of two, and it is why the surface needs no separate animation
    # state to tell a seed from the dump that confirms it.

    def _publish_values(self, values: dict) -> None:
        """Reconcile each reading against what the control already holds.

        THE ONE PLACE A READING BECOMES A VALUE, which is why the widening
        lives here rather than in `values_from_dump`: a dump, a channel-2 echo
        and a cached snapshot all arrive through this, and all three can carry
        seven bits for a control declared at fourteen. See `state.reconcile` —
        the rule is that a seven-bit reading confirming the top seven bits
        keeps the fraction we already hold, because widening it by shifting
        would ratchet a finely-set macro every ten seconds off the idle poll.
        """
        settled = {}
        for pid, reading in values.items():
            try:
                param = self._map.by_id(pid)
            except KeyError:
                continue
            settled[pid] = reconcile(param, reading, self._values.get(pid))
        moved = {pid: reading for pid, reading in settled.items()
                 if self._values.get(pid) != reading}
        if not moved:
            return
        self._values.update(moved)
        self.events.publish(ValuesChanged(values=dict(moved)))

    def _note_homes(self, stated: dict) -> None:
        """These readings are the loaded preset AS IT LOADS: keep them as the
        value a double tap on each dial restores.

        Read back out of `_values`, after `_publish_values`, so a home is at
        the resolution the control is HELD at — a seven-bit reading of a
        fourteen-bit macro is widened there and nowhere else.
        """
        homes = dict(self._homes)
        for pid in stated:
            reading = self._values.get(pid)
            if reading is None or self._map.by_id(pid).scope != "preset":
                continue
            homes[pid] = reading.value
        self._publish_homes(homes)

    def _publish_homes(self, homes: dict[str, int]) -> None:
        if homes == self._homes:
            return
        self._homes = dict(homes)
        self.events.publish(Homes(values=dict(homes)))

    def _publish_labels(self, labels: dict[str, str]) -> None:
        if labels == self._labels:
            return
        self._labels = dict(labels)
        self.events.publish(LabelsChanged(labels=dict(labels)))

    def _publish_identity(self, name: str | None = None, author: str | None = None,
                          tags: tuple[str, ...] | None = None) -> None:
        """None means THIS DID NOT SAY — see events.PresetIdentity."""
        changes: dict = {}
        if name is not None and name != self._name:
            self._name = name
            changes["name"] = name
            # ...AND WHATEVER THE DEVICE REPORTS ABOUT THE MATRIX FROM HERE
            # IS THE NEW PRESET'S OWN STATE, UNTIL A CONTROL SAYS OTHERWISE.
            # `wiring.py`'s RESET baseline used to adopt WHATEVER `Ribbon`
            # arrived next after this event, however much later and whatever
            # had happened meanwhile — an edit landing first would be baked
            # into that Ribbon's own cells and be silently adopted as "the
            # stored state". `identity_changed()` arms the fact `_publish_
            # ribbon` now carries on every `Ribbon` it sends, so wiring can
            # ask instead of re-deriving it from a latch of its own.
            self._conversation.identity_changed()
            # ...and the homes described the preset just left.
            self._homes_armed = True
            self._publish_homes({})
            # A DIFFERENT SOUND IS LOADED, SO WHAT WE WROTE INTO THE LAST ONE
            # IS NO LONGER A CLAIM ABOUT ANYTHING. `(13, 13)` means
            # `Direct1 -> OscFilF1` in every preset and means something
            # different in each — so a verify carried across a preset change
            # would compare an expectation about one sound against a dump of
            # another and report a disagreement with nothing wrong. It fires
            # for a FRONT-PANEL change as well as for our own recall, which is
            # the reason it is here and not in `recall()`.
            #
            # ...AND THE PANEL HAS TO BE TOLD, because it is DRAWING the
            # expectation now. Dropping the set silently would leave the
            # previous sound's edit laid over the new sound's cells — the exact
            # failure `Bridge.stale` exists to prevent everywhere else — so the
            # empty set goes out as an event like any other. `idle` rather than
            # a verdict: nothing was confirmed and nothing was denied, the
            # question simply stopped being about anything.
            if self._patch_expect:
                self._patch_expect.clear()
                self._scheduler.disarm("patch-readback")
                self.events.publish(PatchWrite(
                    state="idle", note="", pending=()))
            self._verifying = False
            # ...AND THE FORMULA READOUT GOES WHOLE, for a reason of its own
            # ON TOP of the one above. A cell holding `formula E` names a
            # DIFFERENT formula in the next sound, so a block left up would be
            # describing the right letter of the wrong preset — and the device
            # has forgotten too: the `ccFormSel` cursor does NOT survive a
            # recall (measured 2026-08-04, F1c), so an outstanding read can
            # never be answered either. ONE emission, saying nothing is held.
            if self._formula_wanted is not None or self._formula.state != "none":
                self._formula_wanted = None
                self._scheduler.disarm("formula-backstop")
                self._publish_formula(FormulaRead())
            # ...and whatever was POKED into the last preset's formulas went
            # with it — the next sound's formulas are the stored ones.
            self._formula_written = False
            self._formula_edits.clear()
            # ...and a saved setting's knobs still in the queue were for the
            # last sound too — a front-panel change after its run finished
            # reaches neither `recall()` nor the applier's own name check.
            self._drop_setting_queue()
        if author is not None and author != self._author:
            self._author = author
            changes["author"] = author
        if tags is not None and tuple(tags) != self._tags:
            self._tags = tuple(tags)
            changes["tags"] = tuple(tags)
        if changes:
            self.events.publish(PresetIdentity(**changes))

    def _publish_slider(self, macro: int | None) -> None:
        if macro == self._slider_macro:
            return
        self._slider_macro = macro
        self.events.publish(SliderMacro(macro=macro))

    def _publish_ribbon(self, cells: dict) -> None:
        if cells == self._ribbon:
            return
        self._ribbon = dict(cells)
        # `clean_since_identity` READ HERE, AT PUBLICATION, NOT CACHED AT THE
        # IDENTITY CHANGE — it has to reflect whatever has happened in the
        # gap between the two, however long that turns out to be. See
        # `Conversation.identity_changed`.
        self.events.publish(Ribbon(cells=dict(cells),
                                   clean=self._conversation.clean_since_identity))

    def _set_stale(self, facets: dict[str, bool]) -> None:
        merged = {**self._stale, **{k: bool(v) for k, v in facets.items()}}
        if merged == self._stale:
            return
        self._stale = merged
        self.events.publish(Stale(facets=dict(merged)))

    def _publish_reading(self) -> None:
        reading = self._conversation.reading
        if reading == self._reading:
            return
        self._reading = reading
        self.events.publish(SyncState(reading=reading))

    def _publish_clock(self, **fields) -> None:
        state = replace(self._clock_state, **fields)
        if state == self._clock_state:
            return
        self._clock_state = state
        self.events.publish(state)

    def _publish_scan(self, **fields) -> None:
        scanner = self._scanner
        if scanner is not None:
            fields = {"running": not scanner.finished, "done": scanner.index,
                      "total": scanner.total, "found": scanner.found,
                      "eta": int(scanner.eta_seconds(self._now)),
                      "name": scanner.current_name, **fields}
        self._scan_state = replace(self._scan_state, **fields)
        self.events.publish(self._scan_state)

    # ── Deferral ─────────────────────────────────────────────────────────

    def _defer_patch(self, dump: Dump) -> None:
        """Build the patch detail on the NEXT tick, not in this call stack.

        `patch_from_dump` is 9.42 ms on the Pi — `matrix_view` groups ~150 ids
        and then packs them into balanced columns — and what it produces is the
        content of a MODAL. At the moment a preset is tapped that modal is shut,
        so every one of those milliseconds was being spent between the macro
        names being set and Qt being allowed to paint them.

        COALESCED BY NAME, so flicking through presets computes one patch rather
        than one per tap: only the newest dump survives to the tick.
        """
        self._scheduler.defer("patch-build", lambda: self._build_patch(dump))

    def _build_patch(self, dump: Dump) -> None:
        """PUBLISHED WHETHER OR NOT IT DIFFERS, unlike everything else here.

        The comparison would be a deep one over ~150 packed ids to save a
        rebind of a modal that is usually shut, and the deferral has already
        collapsed a flick through the browser to one build per frame. Every
        other publisher on this page reports a change because something on
        screen would otherwise move twice; nothing moves here.
        """
        self._patch = patch_from_dump(dump)
        self._matrix_config = dict(dump.matrix)
        self._follow_transpose()
        self.events.publish(PatchDetail(patch=self._patch))

    def _follow_transpose(self) -> None:
        """Hand the keyboard the loaded preset's transposition, when the
        patch states one — so a voice is named by the KEY pressed."""
        if "transpose" in self._patch:
            self._keyboard.transpose = self._patch["transpose"]

    # ── The initial paint ────────────────────────────────────────────────

    def snapshot(self) -> EngineSnapshot:
        """Everything a view built after the engine started needs.

        "Replay every event" is not something an event bus should have to
        promise, and this is also what `render_ui.py` uses to construct a
        surface at a chosen state without driving the instrument.
        """
        return EngineSnapshot(
            connected=self._connected, port_name=self._port_name,
            identity=self._identity, dsp_usage=dict(self._dsp_usage),
            reading=self._reading, stale=dict(self._stale),
            values=dict(self._values), homes=dict(self._homes),
            labels=dict(self._labels),
            preset_name=self._name, author=self._author, tags=self._tags,
            slider_macro=self._slider_macro, ribbon=dict(self._ribbon),
            patch=dict(self._patch), clock=self._clock_state,
            scan=self._scan_state, keyboard=self._keyboard.voices(),
            formula=self._formula, looper=self._looper_state)


class _ScanLink:
    """What `core/scanner.py` expects to be handed, backed by this engine.

    The scanner is shared with the standalone script and predates all of this,
    so it asks for `select_preset`, `request_state(on_dump) -> bool`,
    `collecting` and — optionally — `quiet_for`. Built fresh on each pump so
    that `quiet_for` can be a plain float on the scanner's clock, which is what
    that file reads.
    """

    def __init__(self, engine: Engine, now: float) -> None:
        self._engine = engine
        self._now = now

    def select_preset(self, bank: int, program: int) -> None:
        self._engine._driver.select_preset(bank, program)
        # Every one of a scan's 640 recalls arms the gate, and every one of them
        # needs the backstop: a slot that never answers must not mute the rest
        # of the run.
        self._engine._scheduler.arm("recall-gate-backstop",
                                    self._now + RECALL_SILENCE_S)

    def request_state(self, on_dump) -> bool:
        """Ask for this slot's dump. Returns whether the ask went out.

        A busy device is a REFUSAL rather than a failure — the scanner tries
        again on the next pump rather than losing the slot.

        AND AN ABSENT ONE IS A REFUSAL TOO, which is v1's rule
        (osmose.py:276) and matters more here than it looks. Without it the
        recall still closes the gate, the gate's own backstop opens it three
        seconds later, the request is "sent" into a closed port, and six seconds
        after that the scanner records the slot EMPTY — a positive statement
        that this address holds nothing, written into the library because a
        cable came out. A scan may write only what the instrument said.
        """
        engine = self._engine
        if not engine._driver.connected:
            return False
        if engine._collector.collecting or engine._driver.recall_gate.closed:
            return False
        opened = engine._collector.request_dump(self._now)
        if opened is None:                       # cannot happen; belt and braces
            return False
        engine._driver.request_dump()
        engine._scan_capture = opened
        engine._scan_callback = on_dump
        return True

    @property
    def collecting(self) -> bool:
        return self._engine._collector.collecting

    @property
    def quiet_for(self) -> float:
        return self._engine._collector.quiet_for(self._now)
