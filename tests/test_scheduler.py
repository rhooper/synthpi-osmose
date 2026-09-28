################################################################################
# test_scheduler.py — one tick, and a policy that is data.
#
# Every test here runs at fake time. That is not a convenience: the numbers this
# scheduler exists to hold are an eight-second backstop, a ten-second poll and a
# twenty-minute scan, and a suite that waited for any of them would not be run.
# `tick(now, mode)` takes the clock as an argument, so the whole schedule is
# exercised in microseconds — the same reason core/idle.py and core/scanner.py
# are built that way.
#
# The properties that matter most are the two NEGATIVE ones, because both are
# invisible when broken:
#
#   * a suppressed task does not bank its missed runs (`test_no_backlog_*`).
#     This is the clock-pulse trap generalised — a timer that catches up by
#     firing forty at once is worse than one that missed them, and a scan is
#     640 recalls during which nothing else may touch the instrument.
#   * one task raising does not take the rest of the tick with it
#     (`test_a_task_that_raises_*`). v1 had that isolation for free from having
#     five separate QTimers; collapsing them into one loop is exactly where it
#     would be lost without anybody noticing until the panel went quiet.
################################################################################

import ast
from pathlib import Path

import pytest

from osmose.core import timing
from osmose.core.modes import Mode
from osmose.core.scheduler import Scheduler, Task

NORMAL, SCANNING = Mode.NORMAL, Mode.SCANNING
BOTH = frozenset({NORMAL, SCANNING})


def recorder(log: list, name: str):
    """A `fire` that records (name, now)."""
    return lambda now: log.append((name, now))


# ── Periods ───────────────────────────────────────────────────────────────────

def test_a_periodic_runs_on_the_first_tick_it_is_eligible_for():
    """Not one period after construction. The flush has queued messages waiting
    on it and the hotplug poll is how the device is first noticed."""
    fired = []
    s = Scheduler()
    s.add(Task("flush", recorder(fired, "flush"), period_s=timing.TICK_S))
    s.tick(1000.0, NORMAL)
    assert fired == [("flush", 1000.0)]


def test_a_period_holds_between_runs():
    fired = []
    s = Scheduler()
    s.add(Task("poll", recorder(fired, "poll"), period_s=10.0))
    s.tick(0.0, NORMAL)
    for t in (1.0, 5.0, 9.999):
        s.tick(t, NORMAL)
    assert len(fired) == 1
    s.tick(10.0, NORMAL)
    assert len(fired) == 2


def test_a_period_keeps_its_cadence_over_many_ticks():
    fired = []
    s = Scheduler()
    s.add(Task("poll", recorder(fired, "poll"), period_s=1.0))
    now = 0.0
    for _ in range(1000):                 # 16 seconds of ticks
        s.tick(now, NORMAL)
        now += timing.TICK_S
    # 0.0 through 15.984s: one at t=0 and one per second after it.
    assert len(fired) == 16


def test_a_tick_that_skips_several_periods_fires_once_not_five_times():
    """THE CATCH-UP DECISION, and the reason for it.

    Every periodic in this system is a poll — flush the queue, look for the
    device, ask what state it is in — and a poll only ever wants the latest
    answer. Five flushes in one tick send exactly what one sends; five idle
    polls ask the instrument for five ~650-message dumps back to back, which is
    the storm the rate limiter exists for. And v1 already wrote the rule down
    for the one timer where it cost something: a clock that catches up by firing
    forty at once is worse than one that missed them.
    """
    fired = []
    s = Scheduler()
    s.add(Task("poll", recorder(fired, "poll"), period_s=1.0))
    s.tick(0.0, NORMAL)
    s.tick(50.0, NORMAL)                  # the process was away for 50 seconds
    assert len(fired) == 2


def test_the_period_after_a_skip_is_measured_from_now_not_from_the_missed_due():
    """No debt is carried. Otherwise the tick after a long stall fires again
    immediately, and the one after that, until the arrears are paid off."""
    fired = []
    s = Scheduler()
    s.add(Task("poll", recorder(fired, "poll"), period_s=1.0))
    s.tick(0.0, NORMAL)
    s.tick(50.0, NORMAL)
    s.tick(50.5, NORMAL)
    assert len(fired) == 2
    s.tick(51.0, NORMAL)
    assert len(fired) == 3


# ── Deadlines ─────────────────────────────────────────────────────────────────

def test_a_backstop_is_a_task_with_no_period_that_only_runs_when_armed():
    fired = []
    s = Scheduler()
    s.add(Task("sync-backstop", recorder(fired, "backstop")))
    for t in (0.0, 100.0, 1e6):
        s.tick(t, NORMAL)
    assert fired == []

    s.arm("sync-backstop", 1e6 + timing.SYNC_PATIENCE_S)
    s.tick(1e6 + 7.9, NORMAL)
    assert fired == []
    s.tick(1e6 + 8.0, NORMAL)
    assert len(fired) == 1


def test_a_deadline_that_fires_is_disarmed_not_re_armed():
    """Re-arming is the caller's business. The conversation decides whether an
    expiry gets a second chance, because only it knows whether asking the device
    again would be new information."""
    fired = []
    s = Scheduler()
    s.add(Task("backstop", recorder(fired, "backstop")))
    s.arm("backstop", 5.0)
    s.tick(5.0, NORMAL)
    assert len(fired) == 1
    assert s.armed("backstop") is None
    for t in (6.0, 60.0, 600.0):
        s.tick(t, NORMAL)
    assert len(fired) == 1


def test_disarm_cancels_a_deadline_that_has_not_fired():
    fired = []
    s = Scheduler()
    s.add(Task("recall-gate", recorder(fired, "gate"), modes=BOTH))
    s.arm("recall-gate", 3.0)
    s.disarm("recall-gate")
    s.tick(99.0, NORMAL)
    assert fired == []


def test_disarming_something_that_was_not_armed_is_harmless():
    s = Scheduler()
    s.add(Task("backstop", lambda now: None))
    s.disarm("backstop")
    assert s.armed("backstop") is None


def test_arming_again_moves_the_deadline():
    """The device answered and a new recall went out: the wait is a fresh one,
    not the old one continued."""
    fired = []
    s = Scheduler()
    s.add(Task("backstop", recorder(fired, "backstop")))
    s.arm("backstop", 5.0)
    s.arm("backstop", 12.0)
    s.tick(6.0, NORMAL)
    assert fired == []
    s.tick(12.0, NORMAL)
    assert len(fired) == 1


def test_arming_an_unknown_task_says_so_and_names_what_is_registered():
    s = Scheduler()
    s.add(Task("sync-backstop", lambda now: None))
    with pytest.raises(KeyError) as exc:
        s.arm("sync-backtop", 1.0)          # the typo is the point
    assert "sync-backstop" in str(exc.value)


# ── Modes ─────────────────────────────────────────────────────────────────────

def test_a_task_defaults_to_normal_only():
    """The safe default: a scan owns the instrument, so anything that has not
    thought about it does not run during one."""
    fired = []
    s = Scheduler()
    s.add(Task("flush", recorder(fired, "flush"), period_s=1.0))
    s.tick(0.0, SCANNING)
    assert fired == []


def test_a_task_declared_for_both_modes_runs_in_both():
    """`hotplug` is the case: a cable pulled mid-scan is exactly when the
    surface must notice."""
    fired = []
    s = Scheduler()
    s.add(Task("hotplug", recorder(fired, "hotplug"),
               period_s=timing.HOTPLUG_PERIOD_S, modes=BOTH))
    s.tick(0.0, NORMAL)
    s.tick(1.0, SCANNING)
    assert [n for n, _ in fired] == ["hotplug", "hotplug"]


def test_a_scan_only_task_does_not_run_in_normal():
    fired = []
    s = Scheduler()
    s.add(Task("scan-pump", recorder(fired, "pump"), period_s=timing.TICK_S,
               modes=frozenset({SCANNING})))
    s.tick(0.0, NORMAL)
    assert fired == []
    s.tick(0.016, SCANNING)
    assert len(fired) == 1


def test_no_backlog_when_a_mode_shuts_a_periodic_out():
    """THE PROPERTY THIS MECHANISM EXISTS FOR.

    A scan is ~20 minutes. If the idle poll banked one run per 10 s while it was
    shut out, the tick after the scan finished would ask the instrument for a
    hundred and twenty dumps.
    """
    fired = []
    s = Scheduler()
    s.add(Task("idle-poll", recorder(fired, "poll"),
               period_s=timing.IDLE_DUMP_PERIOD_S))
    s.tick(0.0, NORMAL)
    assert len(fired) == 1
    now = 0.0
    while now < 1200.0:                    # twenty minutes of scanning
        now += timing.TICK_S
        s.tick(now, SCANNING)
    assert len(fired) == 1
    s.tick(now + timing.TICK_S, NORMAL)    # ...and back to normal
    assert len(fired) == 1, "the suppressed runs were banked and discharged"
    s.tick(now + timing.IDLE_DUMP_PERIOD_S, NORMAL)
    assert len(fired) == 2, "it should be back on its ordinary cadence"


def test_a_deadline_that_comes_due_in_the_wrong_mode_is_held_not_dropped():
    """The asymmetry with periods, and it is deliberate.

    A periodic drops what it missed because the next run says everything the
    missed ones would have. A backstop's whole promise is that something WILL be
    noticed, and dropping one silently is how an indicator comes to lie for the
    rest of the session. The cost is bounded at exactly one run, because a
    deadline that fires is disarmed.
    """
    fired = []
    s = Scheduler()
    s.add(Task("sync-backstop", recorder(fired, "backstop")))
    s.arm("sync-backstop", 10.0)
    now = 10.0
    for _ in range(500):
        s.tick(now, SCANNING)
        now += timing.TICK_S
    assert fired == []
    s.tick(now, NORMAL)
    assert len(fired) == 1
    s.tick(now + timing.TICK_S, NORMAL)
    assert len(fired) == 1, "a held deadline is still a ONE-shot"


# ── The `when` predicate ──────────────────────────────────────────────────────

def test_a_false_predicate_holds_a_task_back():
    """`idle-poll`'s real one: browsing a list of 670 presets touches nothing on
    the panel, so the idle timer counts it as an empty room and asks the device
    for a dump — which is regularly still on the wire when the recall goes out."""
    fired = []
    browsing = {"yes": True}
    s = Scheduler()
    s.add(Task("idle-poll", recorder(fired, "poll"), period_s=10.0,
               when=lambda: not browsing["yes"]))
    s.tick(0.0, NORMAL)
    s.tick(10.0, NORMAL)
    assert fired == []
    browsing["yes"] = False
    s.tick(20.0, NORMAL)
    assert len(fired) == 1


def test_a_predicate_that_stays_false_banks_nothing_either():
    fired = []
    open_browser = {"yes": True}
    s = Scheduler()
    s.add(Task("idle-poll", recorder(fired, "poll"), period_s=1.0,
               when=lambda: not open_browser["yes"]))
    for i in range(100):
        s.tick(float(i), NORMAL)
    open_browser["yes"] = False
    s.tick(100.0, NORMAL)
    s.tick(100.5, NORMAL)
    assert len(fired) == 1


def test_the_predicate_is_not_consulted_when_the_task_is_not_due():
    """It is allowed to be cheap, not free — `when` is asked at most once per due
    time, so a predicate that walks the preset list is still a bad idea but a
    property lookup on the engine is not."""
    calls = []
    s = Scheduler()
    s.add(Task("poll", lambda now: None, period_s=10.0,
               when=lambda: calls.append(1) or True))
    s.tick(0.0, NORMAL)
    for t in (1.0, 2.0, 3.0):
        s.tick(t, NORMAL)
    assert len(calls) == 1


def test_a_predicate_that_raises_is_taken_as_false_and_does_not_kill_the_tick():
    fired = []
    s = Scheduler()

    def explode() -> bool:
        raise RuntimeError("the bridge went away")

    s.add(Task("poll", recorder(fired, "poll"), period_s=1.0, when=explode))
    s.add(Task("flush", recorder(fired, "flush"), period_s=1.0))
    s.tick(0.0, NORMAL)
    assert [n for n, _ in fired] == ["flush"]


# ── Deferral ──────────────────────────────────────────────────────────────────

def test_a_deferral_runs_on_the_next_tick():
    fired = []
    s = Scheduler()
    s.defer("patch-build", lambda: fired.append("patch"))
    assert fired == []
    s.tick(0.0, NORMAL)
    assert fired == ["patch"]


def test_a_deferral_runs_once_and_then_is_gone():
    fired = []
    s = Scheduler()
    s.defer("patch-build", lambda: fired.append("patch"))
    s.tick(0.0, NORMAL)
    s.tick(1.0, NORMAL)
    assert fired == ["patch"]


def test_two_deferrals_of_the_same_name_coalesce_into_one():
    """This is what replaces v1's 0 ms `_patch_later` QTimer. The patch build is
    the most expensive thing the seed does; a double-tap through the browser
    used to queue two of them, the first of which was already being thrown
    away."""
    fired = []
    s = Scheduler()
    for i in range(5):
        s.defer("patch-build", lambda i=i: fired.append(i))
    s.tick(0.0, NORMAL)
    assert fired == [4], "last one wins, and only one runs"


def test_deferrals_of_different_names_all_run():
    """Deliberately order-BLIND — `sorted` — because the question here is
    coverage. `test_deferrals_run_in_INSERTION_order` below is the one that
    asks about order, and the two are separated so that a change to the
    ordering fails the test that is about ordering."""
    fired = []
    s = Scheduler()
    s.defer("patch-build", lambda: fired.append("patch"))
    s.defer("reload-library", lambda: fired.append("library"))
    s.tick(0.0, NORMAL)
    assert sorted(fired) == ["library", "patch"]


def test_deferrals_run_in_INSERTION_order():
    """THREE DOCSTRINGS CALL THIS THE MECHANISM AND NOTHING ASSERTED IT.

    MEASURED 2026-08-03: `tick` made to run its deferrals in reverse insertion
    order and the whole repository passed — **0 failures of 1682**. The three
    places that state the ordering IS the mechanism:

      · `scheduler.deferred()` — *"Deferrals run in insertion order, so asking
        this and then deferring is the whole of the mechanism; nothing has to
        name a delay."*
      · `engine.py`'s `reading-off` — *"`Scheduler.defer` is insertion-ordered
        and `_defer_patch` went in first, so this runs immediately after the
        build it is waiting on and no number has to be guessed."*
      · `test_engine.py::test_READING_outlives_the_PATCH_BUILD_it_deferred` —
        *"SEQUENCED THROUGH THE DEFERRAL QUEUE AND NOT TIMED."*

    None of the three could see it. The engine test asserts the state before
    the tick and after it, and BOTH deferrals run inside that one tick — so
    their relative order is invisible to it and it would pass identically if
    `reading-off` ran first, which is the exact fault the 2026-08-03 change was
    made to fix. `test_the_order_within_a_tick_is_deferrals_then_periods_then
    _deadlines` queues one deferral, so it pins deferrals against periodics and
    cannot pin order among deferrals. And its neighbour above sorts.

    The failure this prevents is the one that reads as success: the reading
    indicator going out a frame before the patch it announced was built, which
    is a wrong picture for one frame and nothing on screen saying so.

    FOUR NAMES AND NOT TWO, so the assertion cannot be satisfied by a
    coincidence of two. A dict preserves insertion order in CPython and the
    point is that this code DEPENDS on that rather than merely benefiting from
    it.
    """
    fired = []
    s = Scheduler()
    for name in ("patch-build", "reading-off", "reload-library", "resync"):
        s.defer(name, lambda name=name: fired.append(name))
    s.tick(0.0, NORMAL)

    assert fired == ["patch-build", "reading-off", "reload-library", "resync"], (
        "deferrals no longer run in the order they were queued, and three "
        "docstrings describe that order as the whole sequencing mechanism — "
        "`reading-off` is queued behind `patch-build` precisely so that no "
        "delay has to be guessed.")


def test_deferring_from_inside_a_tick_lands_on_the_next_one():
    """The pending set is snapshotted before any of it runs, so a task that
    defers itself cannot spin the tick."""
    fired = []
    s = Scheduler()

    def again() -> None:
        fired.append("run")
        s.defer("again", again)

    s.defer("again", again)
    s.tick(0.0, NORMAL)
    assert fired == ["run"]
    s.tick(1.0, NORMAL)
    assert fired == ["run", "run"]


def test_a_deferral_is_not_mode_filtered():
    """A deferral is not a policy decision; it is a continuation of one already
    taken, by a caller who was allowed to take it. There is no second path for
    it to run on, so dropping it loses the work outright."""
    fired = []
    s = Scheduler()
    s.defer("patch-build", lambda: fired.append("patch"))
    s.tick(0.0, SCANNING)
    assert fired == ["patch"]


def test_a_deferral_that_raises_does_not_stop_the_tick():
    fired = []
    s = Scheduler()

    def explode() -> None:
        raise RuntimeError("no patch for you")

    s.defer("patch-build", explode)
    s.add(Task("flush", recorder(fired, "flush"), period_s=1.0))
    s.tick(0.0, NORMAL)
    assert [n for n, _ in fired] == ["flush"]


# ── Order ─────────────────────────────────────────────────────────────────────

def test_the_order_within_a_tick_is_deferrals_then_periods_then_deadlines():
    """Deferrals first because they are work handed over from the previous turn.
    Deadlines LAST because that is the half that is load-bearing: v1 puts
    `_expire_sync` after the inbound poll on purpose, "so a dump that arrived on
    this very tick is applied before the wait for it is abandoned". A backstop is
    the last resort, so it is consulted last.

    The deadline task is registered FIRST here, so registration order alone
    cannot produce this answer.
    """
    fired = []
    s = Scheduler()
    s.add(Task("backstop", recorder(fired, "backstop")))
    s.add(Task("flush", recorder(fired, "flush"), period_s=timing.TICK_S))
    s.add(Task("hotplug", recorder(fired, "hotplug"), period_s=1.0))
    s.arm("backstop", 0.0)
    s.defer("patch-build", lambda: fired.append(("patch-build", 0.0)))
    s.tick(0.0, NORMAL)
    assert [n for n, _ in fired] == ["patch-build", "flush", "hotplug", "backstop"]


def test_within_a_group_the_order_is_registration_order():
    """Not alphabetical, and not by deadline. It is the order the engine wrote
    down in one place, and it does not permute when somebody renames a task."""
    fired = []
    s = Scheduler()
    s.add(Task("zebra", recorder(fired, "zebra"), period_s=1.0))
    s.add(Task("aardvark", recorder(fired, "aardvark"), period_s=1.0))
    s.tick(0.0, NORMAL)
    assert [n for n, _ in fired] == ["zebra", "aardvark"]


def test_every_task_is_given_the_same_now():
    """One tick is one instant. Anything comparing two tasks' timestamps — a
    deadline armed by one and read by another — would otherwise see a spread
    that depends on how long the tick took."""
    fired = []
    s = Scheduler()
    s.add(Task("a", recorder(fired, "a"), period_s=1.0))
    s.add(Task("b", recorder(fired, "b")))
    s.arm("b", 500.0)
    s.tick(1234.5, NORMAL)
    assert {t for _, t in fired} == {1234.5}


def test_a_task_fires_at_most_once_per_tick_even_with_both_due():
    fired = []
    s = Scheduler()
    s.add(Task("both", recorder(fired, "both"), period_s=1.0))
    s.arm("both", 0.0)
    s.tick(0.0, NORMAL)
    assert len(fired) == 1
    # The deadline was not spent by the periodic run, so it is still owed.
    assert s.armed("both") == 0.0
    s.tick(0.001, NORMAL)
    assert len(fired) == 2
    assert s.armed("both") is None


# ── Isolation and registration ────────────────────────────────────────────────

def test_a_task_that_raises_does_not_take_the_rest_of_the_tick_with_it():
    """v1 had this for free: five QTimers, each slot called in its own turn of
    the event loop, so a throwing `_on_idle_tick` could not stop `_on_flush`.
    One loop would lose it silently — and on the Pi the app IS the X session, so
    "the flush stopped running" reads as the whole appliance going catatonic."""
    fired = []
    s = Scheduler()

    def explode(now: float) -> None:
        raise RuntimeError("the device went away mid-poll")

    s.add(Task("idle-poll", explode, period_s=1.0))
    s.add(Task("flush", recorder(fired, "flush"), period_s=1.0))
    s.add(Task("backstop", recorder(fired, "backstop")))
    s.arm("backstop", 0.0)
    s.tick(0.0, NORMAL)
    assert [n for n, _ in fired] == ["flush", "backstop"]


def test_a_raising_task_keeps_its_cadence():
    """It is not disabled by throwing. A device that is away for one poll is
    usually back for the next, and a task that quietly stopped rescheduling
    itself would be a worse failure than the exception."""
    calls = []
    s = Scheduler()

    def explode(now: float) -> None:
        calls.append(now)
        raise RuntimeError("boom")

    s.add(Task("poll", explode, period_s=1.0))
    s.tick(0.0, NORMAL)
    s.tick(1.0, NORMAL)
    assert len(calls) == 2


def test_a_duplicate_name_is_refused():
    """`arm`, `disarm` and `defer` address a task by name, so a silent
    replacement would send somebody's backstop to a task they never heard of."""
    s = Scheduler()
    s.add(Task("flush", lambda now: None, period_s=1.0))
    with pytest.raises(ValueError, match="already registered"):
        s.add(Task("flush", lambda now: None, period_s=2.0))


def test_a_nonsense_period_is_refused():
    s = Scheduler()
    with pytest.raises(ValueError, match="positive"):
        s.add(Task("flush", lambda now: None, period_s=0.0))


def test_a_task_with_no_modes_is_refused():
    """It could never run, and a task that never runs is a job somebody thinks
    is being done."""
    s = Scheduler()
    with pytest.raises(ValueError, match="never run"):
        s.add(Task("nowhere", lambda now: None, period_s=1.0,
                   modes=frozenset()))


def test_a_registered_task_is_findable_by_name():
    s = Scheduler()
    s.add(Task("flush", lambda now: None, period_s=1.0))
    assert "flush" in s
    assert "hotplug" not in s


# ── timing.py ─────────────────────────────────────────────────────────────────

def test_every_constant_is_a_positive_float_named_in_seconds():
    """SECONDS, ALWAYS, AND FLOAT. v1 mixes `_MS` integers with `_S` floats in
    the same paragraph and one of the numbers is a tick count
    (`QUIET_TICKS_TO_END_DUMP = 30`). `now` is a float of seconds everywhere in
    v2, so a constant that is not is a unit conversion waiting to be forgotten
    at a call site."""
    names = [n for n in vars(timing) if not n.startswith("_") and n.isupper()]
    assert names, "timing.py has no constants in it"
    for name in names:
        value = getattr(timing, name)
        assert name.endswith("_S"), f"{name} does not say it is in seconds"
        assert isinstance(value, float), f"{name} is {type(value).__name__}, not float"
        assert value > 0, f"{name} is {value}"


def test_the_constants_the_spec_names_are_all_present():
    """§6.3 lists them. A missing one means somebody put a wall-clock number
    back in the file that uses it, which is the state this file exists to end."""
    for name in ("TICK_S", "PULSE_S", "SYNC_PATIENCE_S", "RECALL_SILENCE_S",
                 "STORM_WINDOW_S", "STORM_REPORT_S", "SCAN_SETTLE_S",
                 "SCAN_QUIET_S", "SCAN_SLOT_TIMEOUT_S", "IDLE_POLL_AFTER_S",
                 "IDLE_SWEEP_PERIOD_S", "IDLE_DUMP_PERIOD_S", "READ_PATIENCE_S",
                 "HOTPLUG_PERIOD_S"):
        assert hasattr(timing, name), f"timing.py has lost {name}"


def test_the_idle_poll_is_two_numbers_and_not_one():
    """§4.7's whole economy, expressed as an ordering between two constants.

    v1's single `IDLE_POLL_PERIOD_S` split in two when a channel-2 no-op turned
    out to be a read: the ten seconds went to the CHEAP tier, because that is
    the cadence the panel's responsiveness was tuned at and the sweep is what
    now provides it, and the dump moved to something much rarer. The only
    constraint the design imposes is that the dump be much rarer than the sweep,
    since that is the entire saving — at 10 s the dump tier alone is ~605
    messages every ten seconds for ever.
    """
    assert not hasattr(timing, "IDLE_POLL_PERIOD_S"), (
        "the single-tier constant is back; the sweep and the dump are two "
        "questions of different sizes and cannot share a cadence")
    assert timing.IDLE_SWEEP_PERIOD_S == 10.0, "v1's cadence, carried"
    assert timing.IDLE_DUMP_PERIOD_S >= 10 * timing.IDLE_SWEEP_PERIOD_S
    # A read must not be more patient than the ~620-message exchange it exists
    # to avoid, and a lost echo must never hold its CC out of the NEXT sweep.
    assert timing.READ_PATIENCE_S < timing.SYNC_PATIENCE_S
    assert timing.READ_PATIENCE_S < timing.IDLE_SWEEP_PERIOD_S


def test_the_values_still_match_the_instrument():
    """Carried from v1, not chosen. Each of these cost real time to find and the
    file that held it is named in the comment beside it; this pins the handful
    whose value is an actual measurement rather than a round number."""
    assert timing.SCAN_QUIET_S == 0.35        # longer than a gap WITHIN a burst
    assert timing.SCAN_SETTLE_S == 0.45       # below ~0.35 the device answers old
    assert timing.SYNC_PATIENCE_S == 8.0      # ~2x the honest worst case
    assert timing.RECALL_SILENCE_S == 3.0     # the gate that stops a reboot
    assert timing.STORM_WINDOW_S == 2.0       # a dump is ~1.4s; no healthy device
    assert timing.TICK_S == 0.016             # v1's FLUSH_MS
    assert timing.PULSE_S == 0.002            # v1's CLOCK_MS, its own timer


# ── The clock rule ────────────────────────────────────────────────────────────

CORE = Path(__file__).resolve().parents[1] / "osmose" / "core"

#: Anything that reads the wall clock. Written out rather than matched loosely,
#: so the failure names the call rather than a regex.
CLOCK_CALLS = {
    "time.monotonic", "time.monotonic_ns", "time.time", "time.time_ns",
    "time.perf_counter", "time.perf_counter_ns", "time.process_time",
    "time.localtime", "time.gmtime",
    "datetime.now", "datetime.utcnow", "datetime.today",
    "datetime.datetime.now", "datetime.datetime.utcnow",
    "datetime.datetime.today",
}
CLOCK_IMPORTS = {"monotonic", "monotonic_ns", "perf_counter", "perf_counter_ns",
                 "process_time", "time_ns"}

# ── Temporary allowances ──────────────────────────────────────────────────────
# (file, call) -> the milestone that removes it. Same shape as
# tests/test_layering.py's ALLOWANCES and for the same reason: a known
# violation belongs in a declared, reviewable place, so that quietly widening the
# rule is never the easy path. Empty is the correct state.
#
# It is empty, and it took A7 to get there: `core/scanner.py` was carried
# verbatim from v1 at A1 with `pump(now=None)` falling back to `time.time()` for
# the standalone script, and that script drives v1's own copy of the file, so
# nothing in this package ever took the branch. `now` is required on every
# method of the scanner now, and the whole of core/ is drivable at fake time.
ALLOWANCES: dict[tuple[str, str], str] = {}


def _dotted(node: ast.AST) -> str:
    """`time.monotonic` out of the AST for `time.monotonic()`."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return ""


def _clock_reads(path: Path):
    tree = ast.parse(path.read_text(), filename=str(path))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            name = _dotted(node.func)
            if name in CLOCK_CALLS:
                yield node.lineno, name
        elif isinstance(node, ast.ImportFrom) and node.module == "time":
            for alias in node.names:
                if alias.name in CLOCK_IMPORTS or alias.name == "time":
                    yield node.lineno, f"time.{alias.name}"


def test_nothing_under_core_reads_the_clock():
    """`now` FLOWS IN FROM THE SHELL, and this is what makes the engine testable.

    Every threshold in core/ is a wall-clock number — three minutes to dim, ten
    to save, eight seconds of patience, twenty minutes to scan 640 slots — and a
    module that reads a clock of its own can only be tested by waiting. That is a
    test nobody writes and nobody runs.

    It is asserted here and not by inspection because it is exactly as easy to
    break by accident as the layering rule and exactly as invisible when broken:
    one `time.monotonic()` inside one branch, and a suite that took two seconds
    starts needing eight — or worse, keeps passing while testing a different
    instant from the one the caller meant.

    The shell (`osmose_ui/`, and later the Qt entry point) is the only permitted
    caller. `store/presets.py` stamps a row with `datetime.now` and is out of
    scope on purpose: that is a date written for a human to read, not a schedule
    anything waits on.
    """
    # NON-VACUITY FIRST. `offenders` is empty when the glob matches nothing, so
    # a moved or renamed `osmose/core/` makes this pass over an empty tree —
    # and it is saved today only by accident, because its neighbour shares
    # `CORE` and reads `CORE / "scheduler.py"` directly, which raises. That is
    # a coincidence of two tests and not a check.
    found = sorted(CORE.rglob("*.py"))
    assert len(found) > 10, (
        f"only {len(found)} file(s) under {CORE} — this test reports no "
        f"offenders when it is looking at nothing, so the sweep has to say "
        f"it swept something first")

    offenders = []
    for path in found:
        for line, name in _clock_reads(path):
            if ALLOWANCES.get((path.name, name)):
                continue
            offenders.append(f"  {path}:{line}  {name}() — take `now` as an "
                             f"argument instead")
    assert not offenders, (
        "core/ read the clock. `now` comes from the shell:\n" + "\n".join(offenders))


def test_the_scheduler_itself_imports_no_clock_and_no_qt():
    """Stated on its own because the scheduler is the module most likely to
    acquire one: it is the thing that knows about time, so a helper that "just
    needs the current time" looks reasonable in it and is not.

    An IMPORT rather than a call, because `import time` with no call yet is the
    state a minute before the call — and the prose in this package names QTimer
    and time.monotonic constantly, so this has to read the syntax tree rather
    than the file.
    """
    tree = ast.parse((CORE / "scheduler.py").read_text())
    forbidden = {"time", "datetime", "PySide6", "PySide2", "PyQt5", "PyQt6",
                 "qtcompat", "asyncio", "threading"}
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imported.add((node.module or "").split(".")[0])
    assert not (imported & forbidden), (
        f"scheduler.py imports {sorted(imported & forbidden)} — it takes `now` "
        f"as an argument and runs on the caller's thread")


def test_the_allowance_list_names_a_milestone():
    """An allowance with no owner is a permanent exception wearing a temporary
    label."""
    for (path, call), milestone in ALLOWANCES.items():
        assert milestone.strip(), f"the allowance for {path} -> {call} does not "\
                                  f"say which milestone removes it"
