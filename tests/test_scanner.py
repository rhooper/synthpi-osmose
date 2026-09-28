################################################################################
# test_scanner.py — the bank-walking state machine.
#
# No Qt and no hardware: the point of Scanner being a deadline machine is that
# time is an argument, so a scan that takes half an hour on the instrument runs
# here in microseconds.
################################################################################


from itertools import pairwise

import pytest

from osmose.core.scanner import (
    QUIET_BEFORE_ASK,
    SETTLE,
    TIMEOUT,
    Scanner,
    slots_for,
)
from osmose.store.presets import Observation, PresetDatabase, Source


class FakeDump:
    """What decode() would return for a slot that holds something.

    The control text varies with the name so that two different presets have
    different fingerprints — an identical answer now means "the recall did
    nothing", which is how empty slots are detected.

    EVERY FIELD A REAL `Dump` HAS, even the ones no assertion here reads. It
    used to carry three, and when the scanner began keeping the whole dump
    against each slot this fake was the only thing in the suite that could not
    supply one — seven tests failed on a missing attribute that the real object
    has always had. A stand-in narrower than the thing it stands in for does not
    fail when the code is wrong; it fails when the code grows.
    """

    def __init__(self, name="acid bass"):
        self.preset_name = name
        self.control_text = f"i=cutoff ii=res A=E.E C=BASS n={name}"
        self.matrix = {}
        self.formula = {}
        # ...and again, twice: A4 keyed the formulas by the ccFormSel the device
        # announces, since one refresh describes ONE of forty-four and a single
        # dict keyed by id merged them silently.
        self.formulas = {}
        # The patch points. A real scan captures these — every recall makes the
        # device volunteer a dump, and the whole point of keeping it is that a
        # later recall paints the patch at the moment of the tap.
        self.cells = {}
        self.ch1_cc = {}
        self.ch16_cc = {}
        # ...and it grew again, exactly as the docstring above predicted: A2
        # added the macro fraction register and A3 carried it through the
        # snapshot, and eleven tests failed on this one missing attribute.
        # Hence the test below, so the next field is caught by the fake rather
        # than by whatever reads it.
        self.macro_lsb = {}
        # ...and a fourth time: the DSP load trio off ch16 cc114. Empty is
        # the truthful value — a scan's dumps are configToMidi answers, and
        # only a recall's preamble carries the trio (measured).
        self.dsp_usage = {}
        # ...and the other half of A4: all ninety macros, paired here rather
        # than left to collapse onto forty-eight shared CC numbers in `ch1_cc`.
        self.macros = {}
        self.streams_seen = {1, 20}
        self.complete = True
        self.message_count = 620
        # ...and again, for the third time the docstring above predicted: the
        # live path now keeps the BYTES a dump was made from, so a stand-in
        # that could not say what it was made from failed seventeen tests here
        # rather than in anything that reads it. Empty, and deliberately: this
        # dump was never on a wire, `capture_of` returns None for it, and the
        # scanner's rows are then exactly what they were — which is what makes
        # every other assertion in this file still about the same thing.
        self.terminators = 1
        self.raw = b""

    def mat(self, _id):
        return None


def test_the_fake_dump_is_as_wide_as_a_real_one():
    """A stand-in narrower than the thing it stands in for does not fail when
    the code is wrong — it fails when the code GROWS, in whatever test happens
    to run first, naming an attribute nobody was thinking about."""
    import dataclasses

    from osmose.wire.dump import Dump

    missing = [f.name for f in dataclasses.fields(Dump)
               if not hasattr(FakeDump(), f.name)]
    assert not missing, f"FakeDump has no {missing} — a real Dump does"


class FakeLink:
    """Stands in for the Osmose. Answers whenever `answers` is True."""

    def __init__(self, answers=True, names=None):
        self.recalls, self.answers, self.names = [], answers, names or {}
        self.requests = 0

    def select_preset(self, bank, program):
        self.recalls.append((bank, program))

    def request_state(self, on_dump):
        self.requests += 1
        if not self.answers:
            return True                # accepted, but nothing ever comes back
        slot = self.recalls[-1]
        # Distinct per slot unless the test says otherwise: a real device only
        # repeats itself when the slot is empty.
        name = self.names.get(slot, "preset %d-%d" % slot)
        if name is not None:
            on_dump(FakeDump(name))
        return True


def run(scanner, link, limit=400, step=0.05):
    now, ticks = 0.0, 0
    while scanner.pump(link, now) and ticks < limit:
        now += step
        ticks += 1
    return now


def test_walks_every_slot_in_order():
    db = PresetDatabase.load()
    link = FakeLink(names={(30, 0): "one", (30, 1): "two", (30, 2): "three"})
    scanner = Scanner(db)
    scanner.begin([(30, 0), (30, 1), (30, 2)], now=0.0)
    run(scanner, link)
    assert link.recalls == [(30, 0), (30, 1), (30, 2)]
    assert [p.name for p in db.ordered()] == ["one", "two", "three"]
    assert scanner.found == 3


def test_it_waits_for_the_preset_to_load_before_asking():
    """Below about 0.35s the device answers with the PREVIOUS preset's name,
    so asking early would record every slot shifted by one."""
    db, link = PresetDatabase.load(), FakeLink()
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)
    scanner.pump(link, 0.0)
    assert link.requests == 0, "asked before the preset could load"
    scanner.pump(link, SETTLE - 0.01)
    assert link.requests == 0
    scanner.pump(link, SETTLE)
    assert link.requests == 1


def test_a_slot_that_never_answers_is_recorded_empty_and_the_scan_continues():
    db, link = PresetDatabase.load(), FakeLink(answers=False)
    scanner = Scanner(db)
    scanner.begin([(30, 0), (30, 1)], now=0.0)
    run(scanner, link, step=0.5)
    assert scanner.empty == 2
    assert db.has_slot(30, 0) and db.has_slot(30, 1)
    assert scanner.finished


def test_a_blank_name_means_an_empty_slot_not_a_preset():
    db = PresetDatabase.load()
    link = FakeLink(names={(30, 0): "   "})
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)
    run(scanner, link)
    assert scanner.empty == 1 and db.count() == 0


def test_cancel_stops_at_the_next_slot():
    db, link = PresetDatabase.load(), FakeLink()
    scanner = Scanner(db)
    scanner.begin([(30, n) for n in range(20)], now=0.0)
    run(scanner, link, limit=25)
    scanner.cancel()
    before = scanner.index
    assert scanner.pump(link, 99.0) is False
    assert scanner.index == before, "cancel must not lose or add a slot"


def test_pump_never_blocks_the_caller():
    """The panel scan runs in the UI's event loop; a blocking read would stop
    the progress bar painting and Cancel answering."""
    db, link = PresetDatabase.load(), FakeLink()
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)
    # Time only ever moves because WE move it. If pump slept, this would hang.
    for _ in range(5):
        scanner.pump(link, 0.0)
    assert scanner.index == 0 and not scanner.finished


def test_progress_and_eta():
    db, link = PresetDatabase.load(), FakeLink()
    scanner = Scanner(db)
    scanner.begin([(30, n) for n in range(10)], now=0.0)
    assert scanner.fraction == 0.0
    now = run(scanner, link, limit=12)
    assert 0 < scanner.fraction < 1
    remaining = scanner.eta_seconds(now)
    assert remaining > 0, "an ETA is the only way to know a 30-minute scan is sane"


def test_a_checkpoint_failure_does_not_end_the_scan(tmp_path):
    """Losing the disk should cost the cache, never the run in progress."""
    db, link = PresetDatabase.load(), FakeLink()
    scanner = Scanner(db, save_path=tmp_path / "nonexistent-dir" / "db.json")
    scanner.begin([(30, 0), (30, 1)], save_path=tmp_path / "nope" / "db.json", now=0.0)
    run(scanner, link)
    assert scanner.finished and scanner.found == 2


# ── Choosing what to scan ─────────────────────────────────────────────────────

def test_unscanned_skips_what_is_known():
    db = PresetDatabase.load()
    db.record(Observation(Source.SCAN, "known", (30, 0)))
    db.record(Observation(Source.SCAN, None, (30, 1)))
    slots = slots_for(db, "unscanned", banks=(30,))
    assert (30, 0) not in slots and (30, 1) not in slots
    assert len(slots) == 126


def test_full_rescans_everything():
    db = PresetDatabase.load()
    db.record(Observation(Source.SCAN, "known", (30, 0)))
    assert len(slots_for(db, "full", banks=(30,))) == 128


def test_cancelling_keeps_every_slot_already_read():
    """Cancel must never cost more than the preset in flight.

    Each slot commits as it completes, so cancel has nothing to flush — it only
    stops the loop. Checked through a SECOND connection rather than by
    inspecting the scanner, because "it is still in memory" is not the
    guarantee anyone cares about when they tap Cancel.
    """
    from osmose.store.presets import PresetDatabase

    class Counting(FakeLink):
        def request_state(self, on_dump):
            on_dump(FakeDump(f"preset {self.recalls[-1][1]}"))
            return True

    scanner = Scanner(PresetDatabase.load())
    scanner.begin([(30, n) for n in range(20)], now=0.0)

    link, now = Counting(), 0.0
    while scanner.pump(link, now) and scanner.index < 6:
        now += 0.05
    scanner.cancel()
    assert scanner.pump(link, now + 1) is False, "kept going after cancel"

    committed = PresetDatabase.load()
    assert committed.count() == 6, "completed slots were not committed"
    assert sorted((p.bank, p.program) for p in committed.ordered()) == \
        [(30, n) for n in range(6)]


def test_a_cancelled_scan_resumes_where_it_stopped():
    """The practical consequence: re-running skips what was already read, so a
    long scan can be stopped and picked up rather than restarted."""
    from osmose.store.presets import PresetDatabase

    db = PresetDatabase.load()
    for n in range(6):
        db.record(Observation(Source.SCAN, f"preset {n}", (30, n)))

    remaining = slots_for(PresetDatabase.load(), "unscanned", banks=(30,))
    assert (30, 5) not in remaining
    assert (30, 6) in remaining


# ── Empty slots ───────────────────────────────────────────────────────────────
# Selecting a slot that holds nothing leaves the PREVIOUS preset loaded, so the
# device answers with that preset and the slot looks occupied. Unguarded this
# wrote one preset into 371 addresses of a live database.

def test_an_unchanged_answer_means_the_slot_was_empty():
    db = PresetDatabase.load()
    link = FakeLink(names={(30, 0): "real one", (30, 1): "real one",
                           (30, 2): "real one"})
    scanner = Scanner(db)
    scanner.begin([(30, 0), (30, 1), (30, 2)], now=0.0)
    run(scanner, link)
    assert scanner.found == 1, "recorded the same preset at several addresses"
    assert scanner.empty == 2
    assert [(p.bank, p.program) for p in db.ordered()] == [(30, 0)]


def test_two_presets_sharing_a_name_are_both_kept():
    """The fingerprint covers the macro labels and matrix, not just the name,
    so presets that merely share a name are still told apart."""
    db = PresetDatabase.load()

    class Link(FakeLink):
        def request_state(self, on_dump):
            slot = self.recalls[-1]
            dump = FakeDump("same name")
            dump.control_text = f"i=different-{slot[1]}"    # genuinely different
            on_dump(dump)
            return True

    scanner = Scanner(db)
    scanner.begin([(30, 0), (30, 1)], now=0.0)
    run(scanner, Link())
    assert scanner.found == 2, "discarded a real preset that shared a name"


def test_seeding_catches_a_run_that_begins_on_empty_slots():
    """Without a seed the FIRST slot is recorded as holding whatever happened
    to be loaded already — which is how bank 90 slot 0 acquired a preset that
    actually lives in a factory bank."""
    db = PresetDatabase.load()
    loaded = FakeDump("already loaded")
    link = FakeLink(names={(90, 0): "already loaded", (90, 1): "already loaded"})

    scanner = Scanner(db)
    scanner.begin([(90, 0), (90, 1)], now=0.0)
    scanner.seed(loaded)                 # what the device holds right now
    run(scanner, link)
    assert scanner.found == 0, "invented a preset in an empty bank"
    assert scanner.empty == 2


def test_without_seeding_only_the_first_slot_can_be_wrong():
    """Stated so the limit is explicit: seeding is what closes it."""
    db = PresetDatabase.load()
    link = FakeLink(names={(90, n): "already loaded" for n in range(4)})
    scanner = Scanner(db)
    scanner.begin([(90, n) for n in range(4)], now=0.0)
    run(scanner, link)
    assert scanner.found == 1 and scanner.empty == 3


# ── Re-reading the empty slots ────────────────────────────────────────────────
# `unscanned` deliberately skips slots already found empty — that is what stops
# a resumed scan retrying every gap forever. The consequence is that nothing
# ever revisits them, and an empty slot is not permanently empty: the library
# changes, and an early scan could record one wrongly.

def test_empty_slots_are_their_own_mode():
    db = PresetDatabase.load()
    db.record(Observation(Source.SCAN, "holds something", (30, 0)))
    db.record(Observation(Source.SCAN, None, (30, 1)))
    db.record(Observation(Source.SCAN, None, (30, 2)))

    assert slots_for(db, "empty", banks=(30,)) == [(30, 1), (30, 2)]
    unscanned = slots_for(db, "unscanned", banks=(30,))
    assert (30, 1) not in unscanned, "an empty slot is not unscanned"
    assert (30, 0) not in unscanned
    assert len(slots_for(db, "full", banks=(30,))) == 128


def test_re_reading_an_empty_slot_can_find_a_preset():
    """The point of the mode: a slot recorded bare can turn out to hold
    something, and then it stops being empty."""
    db = PresetDatabase.load()
    db.record(Observation(Source.SCAN, None, (30, 5)))
    assert (30, 5) in slots_for(db, "empty", banks=(30,))

    scanner = Scanner(db)
    scanner.begin([(30, 5)], now=0.0)
    run(scanner, FakeLink(names={(30, 5): "found after all"}))

    assert db.get("found after all").program == 5
    assert (30, 5) not in slots_for(db, "empty", banks=(30,))


def test_a_scan_keeps_the_dump_it_already_captured():
    """A scan recalls each slot and reads a dump back — the same dump that says
    what every control is set to, which it used to throw away once it had the
    name and labels out of it. Keeping it fills the whole library's value cache
    for no extra device traffic, and it is the cleanest snapshot there is:
    taken right after a recall with nothing having touched the instrument."""
    db = PresetDatabase.load()
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)
    run(scanner, FakeLink(names={(30, 0): "acid bass"}))

    kept = db.snapshot_for(30, 0)
    assert kept is not None
    assert kept["preset_name"] == "acid bass"
    assert kept["messages"] == 620


# ── Waiting for the instrument to stop talking ────────────────────────────────
# SETTLE alone is a bet that the device has finished in 0.45s. When it has not,
# the dump that comes back describes the preset BEFORE the one just recalled,
# and nothing about that read looks wrong — the row is a real preset with a real
# name, so the scan carries on one slot behind. Measured on the hardware
# 2026-07-31: seven of bank 30's first thirty-three slots recorded the previous
# slot's preset. See QUIET_BEFORE_ASK.

class ChattyLink(FakeLink):
    """A device that is still talking. `quiet_for` is what the real Osmose
    exposes; a link without it is taken to be quiet."""

    quiet_for = 0.0


def test_it_will_not_ask_while_the_device_is_still_talking():
    """The window the bug lives in: nothing is being COLLECTED, and the
    instrument has not finished either — a preset load is two bursts with a gap,
    and a collection closes after half a second of quiet."""
    db, link = PresetDatabase.load(), ChattyLink()
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)

    scanner.pump(link, 0.0)               # SELECT: the recall goes out
    scanner.pump(link, SETTLE)            # settle has passed...
    assert link.requests == 0, "asked while the device was still sending"


def test_it_asks_once_the_device_falls_silent():
    db, link = PresetDatabase.load(), ChattyLink()
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)

    scanner.pump(link, 0.0)
    scanner.pump(link, SETTLE)
    assert link.requests == 0

    link.quiet_for = QUIET_BEFORE_ASK     # the burst ends
    scanner.pump(link, SETTLE + 0.01)
    assert link.requests == 1


def test_a_device_that_never_goes_quiet_does_not_stall_the_scan():
    """The stuck-dumping Osmose this project has already met would otherwise
    never look quiet, and the scan would sit on its first slot forever."""
    db, link = PresetDatabase.load(), ChattyLink()
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)

    scanner.pump(link, 0.0)
    scanner.pump(link, SETTLE)
    assert link.requests == 0
    scanner.pump(link, SETTLE + TIMEOUT + 0.01)
    assert link.requests == 1, "the backstop must let it ask anyway"


def test_a_link_without_the_property_is_taken_to_be_quiet():
    """A link that never turns ConfigToMidi on has no `quiet_for` and needs
    none: nothing is volunteered between its request and the answer."""
    db, link = PresetDatabase.load(), FakeLink()
    assert not hasattr(link, "quiet_for")
    scanner = Scanner(db)
    scanner.begin([(30, 0)], now=0.0)
    scanner.pump(link, 0.0)
    scanner.pump(link, SETTLE)
    assert link.requests == 1


# ── A DEVICE THAT IS BEHIND ───────────────────────────────────────────────────
#
# THE FAILURE THIS WHOLE MILESTONE EXISTS TO MAKE IMPOSSIBLE, replayed.
#
# A rescan of bank 30 on 2026-07-31 shifted seven of its first thirty-three
# slots, and an audit found bank 34 holding 81 rows across programs 0-97 with
# SEVENTEEN GAPS — the instrument has presets at those gaps and the database has
# them one slot out. One mechanism produces both symptoms at once:
#
#   1. the scan recalls slot N and asks before the load has finished;
#   2. the device answers out of the edit buffer, which still holds slot N-1;
#   3. that answer is byte-for-byte the previous slot's, so the fingerprint that
#      detects an EMPTY SLOT concludes "nothing happened" and writes slot N as
#      empty — THAT IS WHERE A GAP COMES FROM;
#   4. by the next slot the device has caught up, so slot N+1 is written with
#      slot N's preset, and the run carries on one behind.
#
# Every row it writes is a real preset with a real name and every gap looks like
# a slot that genuinely holds nothing, so nothing in the run reports a fault.
# The only defence is not to ask until the instrument has both had SETTLE and
# actually stopped talking, and the tests below are the proof that it does not:
# the first drives the machine against a device that is behind, and the second
# turns the silence test off and shows the same harness producing exactly the
# shift and the gap. A test with no negative control here would pass against a
# scanner that had never heard of `quiet_for`.

#: Five adjacent slots, all occupied. Adjacent and all occupied on purpose:
#: every gap in the result is then an INVENTED one.
LIBRARY = {(30, 0): "one", (30, 1): "two", (30, 2): "three",
           (30, 3): "four", (30, 4): "five"}

#: What the instrument holds when the scan starts — not one of the five, so the
#: first slot's answer is distinguishable from every later one.
BEFORE = "loaded before the scan"


class LaggingLink(FakeLink):
    """An Osmose that takes real time to change preset, and TALKS while it does.

    Three things make it a fair replay of the instrument this went wrong on:

    LOADS ARE SEQUENTIAL, NOT SUPERSEDING. A recall that arrives while one is
    still in flight queues behind it, so the device falls further and further
    behind a scan that is outrunning it — which is what "the run carries on one
    behind until the device catches up" describes. A model that abandoned the
    load in flight could never produce a shifted row at all, only gaps.

    AN ANSWER COMES OUT OF THE EDIT BUFFER. `request_state` reports whatever is
    loaded AT THAT INSTANT, with no indication that it is late. This is the
    whole fault: there is no error to detect, only a stale truth.

    A LOAD IS NOISY. `quiet_for` is 0 for as long as anything is in flight —
    the announcement, then the configuration the device volunteers on every
    load. That is what a scanner is entitled to notice, and the only thing
    that separates "the device has not answered yet" from "the device has
    answered and is done".
    """

    def __init__(self, names, slow=(), load_s=0.1, slow_load_s=1.0,
                 drifting=False):
        super().__init__(names=names)
        self.load_s, self.slow_load_s, self.slow = load_s, slow_load_s, set(slow)
        self.drifting = drifting
        self.now = 0.0
        self.loaded = BEFORE            # the preset in the edit buffer, by name
        self.answers: list[tuple[float, str]] = []
        self._reads = 0
        self._queue: list[tuple[int, int]] = []
        self._ready_at = 0.0
        self._silent_since = float("-inf")

    # ── The instrument's side ────────────────────────────────────────────

    def select_preset(self, bank, program):
        self.recalls.append((bank, program))
        self._queue.append((bank, program))
        if len(self._queue) == 1:
            self._ready_at = self.now + self._load_s((bank, program))

    @property
    def quiet_for(self):
        self._catch_up()
        return 0.0 if self._queue else self.now - self._silent_since

    def request_state(self, on_dump):
        self._catch_up()
        self.requests += 1
        self.answers.append((self.now, self.loaded))
        dump = FakeDump(self.loaded)
        if self.drifting:
            # TWO READS OF THE SAME PRESET ARE NOT ALWAYS BYTE-IDENTICAL, and
            # that is what decides WHICH symptom a shift produces. Stream 20
            # carries live configuration, so a second read often differs
            # somewhere — and then the empty-slot fingerprint does NOT fire, and
            # the late answer is filed as a real row: the same name on two
            # CONSECUTIVE slots, which is the tell
            # `scripts/repair_shifted_slots.py` hunts for. When the two
            # reads ARE identical the fingerprint fires instead and the slot is
            # written empty, which is where a gap comes from. One fault, two
            # faces, and the scan must be proof against both.
            dump.matrix = {1: self._reads}
        self._reads += 1
        on_dump(dump)
        return True

    # ── Time passing ─────────────────────────────────────────────────────

    def _load_s(self, slot):
        return self.slow_load_s if slot in self.slow else self.load_s

    def _catch_up(self):
        while self._queue and self.now >= self._ready_at:
            slot = self._queue.pop(0)
            # AN EMPTY SLOT LEAVES THE PREVIOUS PRESET LOADED — the device has
            # nothing to put there, so it puts nothing.
            self.loaded = self.names.get(slot) or self.loaded
            self._silent_since = self._ready_at
            if self._queue:
                self._ready_at += self._load_s(self._queue[0])


def drive(scanner, link, limit=4000, step=0.05):
    """Pump until the run ends, moving the link's clock with the scanner's."""
    now = 0.0
    link.now = now
    while scanner.pump(link, now) and limit:
        now += step
        link.now = now
        limit -= 1
    return now


def outcome(db):
    return {(p.bank, p.program): p.name for p in db.ordered()}


@pytest.mark.parametrize("drifting", [False, True],
                         ids=["identical-reads", "drifting-reads"])
def test_a_device_that_is_behind_never_shifts_a_slot_or_invents_a_gap(drifting):
    """Both symptoms, against a device that lags by more than SETTLE.

    Slots 1 and 3 take a second to load where SETTLE is 0.45 — so on SETTLE
    alone the scan would ask twice while the edit buffer still held the slot
    before. Waiting for silence as well means it never asks early at all, and
    the run comes out exactly right rather than merely mostly right.

    Both flavours of device, because the two symptoms are decided by something
    the scan cannot control: whether two reads of one preset come back
    identical. See `LaggingLink.request_state`.
    """
    db = PresetDatabase.load()
    link = LaggingLink(LIBRARY, slow={(30, 1), (30, 3)}, drifting=drifting)
    scanner = Scanner(db)
    scanner.begin(list(LIBRARY), now=0.0)
    scanner.seed(FakeDump(BEFORE))       # what the device holds right now
    drive(scanner, link)

    assert scanner.finished
    stored = outcome(db)

    shifted = {slot: name for slot, name in stored.items()
               if name != LIBRARY[slot]}
    assert not shifted, (
        "a slot was recorded with another slot's preset: %s — this is the "
        "failure that put seven wrong rows into bank 30" % shifted)

    gaps = sorted(slot for slot in LIBRARY if slot not in stored)
    assert not gaps, (
        "slots %s hold a preset and were recorded as empty — that is where "
        "bank 34's seventeen gaps came from" % gaps)

    assert stored == LIBRARY
    assert scanner.empty == 0 and scanner.found == len(LIBRARY)


def test_every_answer_the_scan_believed_was_asked_for_after_the_load():
    """The mechanism, asserted directly rather than through its consequence.

    `stored == LIBRARY` could in principle come out right for the wrong reason
    — two errors cancelling, a device that happened to be quick. This says the
    thing itself: not one of the questions was put to an instrument that had
    not yet finished the load it was being asked about.
    """
    db = PresetDatabase.load()
    link = LaggingLink(LIBRARY, slow={(30, 1), (30, 3)})
    scanner = Scanner(db)
    scanner.begin(list(LIBRARY), now=0.0)
    scanner.seed(FakeDump(BEFORE))
    drive(scanner, link)

    wanted = [LIBRARY[slot] for slot in LIBRARY]
    assert [name for _, name in link.answers] == wanted, \
        "the device answered with a preset other than the one just recalled"


def test_and_without_the_silence_test_it_shifts_and_leaves_a_gap(monkeypatch):
    """THE NEGATIVE CONTROL, and the reason the two above prove anything.

    The same device, the same slots, the same harness — with only the silence
    test turned off, which is precisely the scanner as it was when it corrupted
    bank 34. Both symptoms appear, and they appear together, because they are
    one fault: a row written where nothing lives, and a gap where a preset does.

    If this test ever passes clean, the harness has stopped being able to
    express the failure and the two tests above have quietly become decoration.
    """
    monkeypatch.setattr("osmose.core.scanner.QUIET_BEFORE_ASK", 0.0)

    db = PresetDatabase.load()
    link = LaggingLink(LIBRARY, slow={(30, 1), (30, 3)})
    scanner = Scanner(db)
    scanner.begin(list(LIBRARY), now=0.0)
    scanner.seed(FakeDump(BEFORE))
    drive(scanner, link)

    stored = outcome(db)
    shifted = {slot: name for slot, name in stored.items()
               if name != LIBRARY[slot]}
    gaps = sorted(slot for slot in LIBRARY if slot not in stored)

    assert shifted, "the harness can no longer produce a shifted row"
    assert gaps, "the harness can no longer produce an invented gap"
    assert scanner.empty == len(gaps)


def test_and_when_two_reads_differ_the_shift_is_filed_as_a_real_row(monkeypatch):
    """THE OTHER FACE OF THE SAME FAULT, and the harder one to notice.

    When two reads of one preset are not byte-identical the empty-slot
    fingerprint does not fire, so nothing is written empty — the late answer is
    filed as a genuine preset, and the library ends up with ONE NAME ON TWO
    CONSECUTIVE SLOTS. No gap, no missing row, nothing that looks like an
    error; `scripts/repair_shifted_slots.py` exists because the only way
    to find it afterwards is to diff against a known-good copy.
    """
    monkeypatch.setattr("osmose.core.scanner.QUIET_BEFORE_ASK", 0.0)

    db = PresetDatabase.load()
    link = LaggingLink(LIBRARY, slow={(30, 1), (30, 3)}, drifting=True)
    scanner = Scanner(db)
    scanner.begin(list(LIBRARY), now=0.0)
    scanner.seed(FakeDump(BEFORE))
    drive(scanner, link)

    stored = outcome(db)
    slots = sorted(stored)
    twice = [(a, b) for a, b in pairwise(slots)
             if stored[a] == stored[b]]
    assert twice, ("the harness can no longer produce the duplicate-row "
                   "symptom: %s" % stored)
    assert scanner.empty == 0, \
        "this flavour writes no gaps at all — that is what makes it invisible"
