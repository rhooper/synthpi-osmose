################################################################################
# scanner.py — walking the banks to learn preset names.
#
# Qt-free, and driven entirely from the engine's tick: `begin_scan` builds one
# of these, the `scan-pump` Task pumps it, and it is the ONE consumer of dumps
# while `Mode.SCANNING` holds (spec §4.6). Everything else — the flush, the idle
# poll, the sync backstop, the clock — is an absence rather than a suppression,
# because a task whose modes exclude SCANNING simply does not fire.
#
# NON-BLOCKING, because that tick is also the surface's. A slot takes about two
# seconds and a blocking read would freeze the panel for every one of them — the
# progress bar would not paint and Cancel would not answer. So this is a
# deadline machine: `pump(link, now)` returns immediately, and the caller keeps
# calling it.
#
#     SELECT ──send recall──► SETTLE ──deadline──► ASK ──dump or timeout──► RECORD
#       ▲                                                                     │
#       └─────────────────────── next slot ◄──────────────────────────────────┘
#
# Every preset is checkpointed as it is read, so stopping — Cancel, a crash, or
# the X server going away — costs one preset rather than the run.
#
# `now` IS AN ARGUMENT AND HAS NO DEFAULT. v1 spells `pump(now=None)` and falls
# back to `time.time()`, for the standalone scan script's benefit — and that
# script drives v1's own `osmose_ui/device/scanner.py`, so nothing in this
# package ever took the branch. It is gone: a twenty-minute scan is testable in
# microseconds only for as long as every clock in it comes from the shell, and a
# default is a clock waiting to be read.
# `tests/test_scheduler.py::test_nothing_under_core_reads_the_clock` is what
# holds that.
################################################################################

from dataclasses import dataclass, field

from ..log import logger
from ..store.presets import (
    ALL_BANKS,
    PresetDatabase,
    Source,
    UntrustedDatabase,
)
from ..wire.dump import decode
from .observations import RecordInstruction, empty_slot, observation_from_dump
from .timing import SCAN_QUIET_S, SCAN_SETTLE_S, SCAN_SLOT_TIMEOUT_S

log = logger("scan")

# THE THREE WAITS, NAMED HERE AND VALUED IN core/timing.py. One grep there
# answers "what waits on the instrument, and for how long", and that only stays
# true while these are aliases rather than second copies — v1 has the numbers
# here and the comparable ones in midi_link.py, which is exactly the drift
# timing.py exists to end. The full reasoning for each is beside its constant
# there; what follows is the short form, because a reader of this file still has
# to know what the wait is FOR.

#: How long to let a preset actually load before asking what is there. Below
#: about 0.35s the device answers with the OLD preset's name.
SETTLE = SCAN_SETTLE_S

#: Give up on a slot rather than hang the whole scan on one bad read.
TIMEOUT = SCAN_SLOT_TIMEOUT_S

#: ...AND THE INSTRUMENT MUST HAVE STOPPED TALKING, which is a different
#: condition and the one that was missing. `SETTLE` alone is a bet that the
#: device has finished; when it has not, the dump that comes back describes the
#: preset BEFORE the one just recalled, and nothing about that read looks wrong
#: — it is a real preset with a real name, so the run simply carries on one slot
#: behind until the device catches up.
#:
#: IT HAS TWO FACES, decided by something the scan cannot control. If the two
#: reads are byte-identical the empty-slot fingerprint fires and the skipped
#: slot is written EMPTY — a GAP, which is bank 34's 81 rows across programs
#: 0-97 with seventeen holes in them. If they differ anywhere the fingerprint
#: does not fire, nothing is written empty, and one name lands on two
#: CONSECUTIVE slots instead — which is what
#: `scripts/repair_shifted_slots.py` hunts for. Measured 2026-07-31:
#: seven of bank 30's first thirty-three. `tests/test_scanner.py` replays
#: both, with the guard on and off.
#:
#: The cause is that `collecting` answers "is a burst arriving", not "has the
#: instrument finished". There is a window in which nothing is being collected
#: and the device is not finished either; waiting for real silence closes it.
QUIET_BEFORE_ASK = SCAN_QUIET_S

SELECT, SETTLE_WAIT, ASK, DONE = "select", "settle", "ask", "done"


@dataclass
class Scanner:
    """Walks a list of slots, recording what each one holds.

    The caller supplies a `link` — `engine._ScanLink` is the one that exists —
    with three methods and one optional property:

        select_preset(bank, program)     send the recall
        request_state(on_dump) -> bool   ask for a dump, call back when whole
        collecting -> bool               is a dump still arriving
        quiet_for -> float               how long the instrument has been silent
    """

    db: PresetDatabase
    slots: list[tuple[int, int]] = field(default_factory=list)
    index: int = 0
    found: int = 0
    empty: int = 0
    cancelled: bool = False
    started_at: float = 0.0
    current_name: str = ""
    # Retained so existing callers keep working; the store knows its own URL.
    save_path: object = None
    # The device's answer for the previous slot. Seeded before the first slot
    # is read, so a run that BEGINS on empty slots is caught too — otherwise
    # the first one would still be recorded as holding whatever was loaded.
    _last_print: object = None

    _state: str = DONE
    _deadline: float = 0.0
    _dump: object = None

    # ── Lifecycle ────────────────────────────────────────────────────────

    def begin(self, slots, save_path=None, *, now: float) -> None:
        """Start a run. Refuses outright if the store could not be opened.

        Checked here so a scan never begins work it cannot record, rather than
        discovering it slot by slot.

        `now` is keyword-only and required: see the header.
        """
        self.slots = list(slots)
        self.index = self.found = self.empty = 0
        self.cancelled = False
        self.started_at = now
        self.current_name = ""
        self.save_path = save_path
        self._last_print = None
        self._dump = None
        if not self.db.trustworthy:
            log.error("refusing to start: the database could not be read, "
                      "so scanning would replace it")
            self.cancelled = True
            self._state = DONE
            return
        self._state = SELECT if self.slots else DONE

    def cancel(self) -> None:
        """Stop at the next slot boundary. Always safe: already checkpointed."""
        self.cancelled = True
        self._state = DONE

    @property
    def running(self) -> bool:
        return self._state != DONE

    @property
    def finished(self) -> bool:
        return self._state == DONE

    @property
    def total(self) -> int:
        return len(self.slots)

    @property
    def slot(self) -> tuple[int, int] | None:
        return self.slots[self.index] if self.index < len(self.slots) else None

    @property
    def fraction(self) -> float:
        return self.index / self.total if self.total else 0.0

    def eta_seconds(self, now: float) -> float:
        if not self.index or self.finished:
            return 0.0
        return ((now - self.started_at) / self.index) * (self.total - self.index)

    # ── The machine ──────────────────────────────────────────────────────

    def pump(self, link, now: float) -> bool:
        """Advance by whatever is possible right now. Never blocks.

        Returns True while there is still work to do.
        """
        if self._state == DONE:
            return False

        if self._state == SELECT:
            bank, program = self.slots[self.index]
            link.select_preset(bank, program)
            self._dump = None
            self._deadline = now + SETTLE
            self._state = SETTLE_WAIT

        elif self._state == SETTLE_WAIT:
            # Both conditions, and the second is the one that was missing: the
            # settle time has passed AND the instrument has actually stopped
            # talking. See QUIET_BEFORE_ASK.
            # NOT COLLAPSED, and SIM102 offers to. The outer condition is
            # about the DEVICE being ready and the inner one about our
            # request being accepted, and each carries the comment that
            # says which fault it exists for.
            if now >= self._deadline and self._quiet(link, now):  # noqa: SIM102
                # A busy device can refuse; try again on the next pump rather
                # than losing the slot.
                if link.request_state(self._receive):
                    self._deadline = now + TIMEOUT
                    self._state = ASK

        elif self._state == ASK:
            if self._dump is not None:
                self._record(self._dump)
            elif now >= self._deadline:
                self._record(None)          # nothing came back: treat as empty

        return self._state != DONE

    def _quiet(self, link, now: float) -> bool:
        """Whether the instrument has stopped talking, with a backstop.

        IT IS THE COLLECTOR'S SILENCE, NOT `collecting`. `engine._ScanLink`
        answers this from `Collector.quiet_for`, which measures the PORT and not
        the collection — so chatter that opens no capture still counts as the
        instrument talking. That is the whole window: `collecting` is False, the
        device is plainly not finished, and asking there is what put the
        previous slot's preset into seven of bank 30's first thirty-three.

        `quiet_for` is OPTIONAL on the link, and a link without it is taken to
        be quiet — which is what this did before, and is what a link that never
        turns ConfigToMidi on needs, since nothing is then volunteered between
        its request and the answer.

        The backstop matters as much as the condition. A device that chatters
        continuously — the stuck-dumping one this project has already met —
        would otherwise never look quiet and the scan would stall on its first
        slot forever. After SETTLE + TIMEOUT it asks anyway and takes its
        chances, which is exactly the old behaviour and no worse.
        """
        quiet_for = getattr(link, "quiet_for", None)
        if quiet_for is None or quiet_for >= QUIET_BEFORE_ASK:
            return True
        if now >= self._deadline + TIMEOUT:
            log.warning("slot %s: the device has not gone quiet in %.0fs — "
                        "asking anyway", self.slot, TIMEOUT)
            return True
        return False

    def _receive(self, dump) -> None:
        """The device's dump callback. Only stores it; pump does the work, so
        recording never happens re-entrantly from inside the MIDI layer."""
        self._dump = dump

    def _record(self, dump) -> None:
        bank, program = self.slots[self.index]
        # Both drivers hand over a decoded Dump; a raw message list is accepted
        # too so a caller with its own collector needs no extra step. Decoded
        # HERE rather than inside the mapping, because `_fingerprint` reads the
        # same object and used to be handed the raw one.
        if dump is not None and not hasattr(dump, "preset_name"):
            dump = decode(dump)

        # ONE MAPPING, SHARED WITH THE PLAY-THROUGH PATH. `clean=True` because
        # a scan's dump is the cleanest snapshot there is: taken right after a
        # recall, with nothing having touched the instrument since.
        entry = None if dump is None else observation_from_dump(
            dump, RecordInstruction(source=Source.SCAN, slot=(bank, program),
                                    clean=True))

        # An EMPTY SLOT DOES NOT BLANK THE NAME. Selecting a slot that holds
        # nothing leaves the previous preset loaded, so the device answers with
        # that preset and the slot looks occupied. Unguarded, this wrote one
        # preset called "vorelso" into 123 of bank 90's 128 slots and all 128
        # of bank 91 — 371 fabricated rows in a live database.
        #
        # The tell is that the device's whole answer is unchanged, so the
        # fingerprint covers the macro labels and matrix as well as the name:
        # two different presets that merely share a name still differ, and only
        # a genuinely identical answer counts as "nothing happened".
        if entry is not None:
            print_ = self._fingerprint(dump)
            if print_ == self._last_print:
                entry = None
            self._last_print = print_

        try:
            if entry is None:
                self.db.record(empty_slot((bank, program)))
                self.empty += 1
                self.current_name = ""
            else:
                self.db.record(entry)
                self.found += 1
                self.current_name = entry.name
        except UntrustedDatabase as error:
            log.error("stopping: %s", error)
            self.cancel()
            return

        # SAY WHAT EACH SLOT ANSWERED. A scan is twenty minutes of the
        # instrument playing to itself and it logged nothing at all between
        # start and finish, so when it recorded seven slots with the wrong
        # preset there was no record of what it had actually been told. One
        # line a slot is two hundred lines for a bank, which is the right price.
        log.debug("slot %d:%-3d -> %s", bank, program,
                  "empty" if entry is None else repr(entry.name))

        self.index += 1
        # There is no checkpoint step. Each record() commits its own row, so
        # the database is never behind the scan by more than the slot in
        # flight, and there is no accumulated copy to write back.
        self._state = (DONE if self.cancelled or self.index >= len(self.slots)
                       else SELECT)

    @staticmethod
    def _fingerprint(dump):
        """Everything the device said, condensed for comparison.

        Deliberately more than the name: presets can share a name across banks
        while differing in every other respect, and treating those as "nothing
        happened" would lose real presets.
        """
        matrix = getattr(dump, "matrix", None) or {}
        return ((dump.preset_name or "").strip(),
                (dump.control_text or "").strip(),
                tuple(sorted(matrix.items())))

    def seed(self, dump) -> None:
        """Tell the scanner what is loaded BEFORE the first slot is selected.

        Without this the first slot of a run is recorded as holding whatever
        happened to be loaded already, which is how bank 90 slot 0 acquired a
        preset that lives in a factory bank.
        """
        self._last_print = self._fingerprint(dump)


# What each scan mode covers. `user` exists on its own because those are the
# presets you made, they are the ones worth having named, and there are only
# five banks of them — a few minutes rather than twenty.
# `user` is gone with banks 90-94: they are not addressable on this device and
# scanning them fabricated 371 rows.
MODES = {"unscanned": ALL_BANKS, "empty": ALL_BANKS, "full": ALL_BANKS}


def slots_for(db: PresetDatabase, mode: str, banks=None) -> list[tuple[int, int]]:
    """Which slots a scan mode covers.

    `unscanned` is what has never been looked at, `empty` re-reads the ones
    found holding nothing, and `full` re-reads the lot.
    """
    banks = banks if banks is not None else MODES.get(mode, ALL_BANKS)
    if mode == "full":
        return db.all_slots(banks)
    if mode == "empty":
        return db.empty_slots(banks)
    return db.unscanned_slots(banks)
