################################################################################
# scheduler.py — one clock, and a policy that is data.
#
# v1 has five QTimers (midi_link.py:127-176): flush at 16 ms, hotplug at 1 s,
# idle at 1 s, clock pulse at 2 ms, and a 0 ms single-shot for the patch build.
# Each carries its own suppression rules in its own handler, and the rules
# overlap — "a scan owns the instrument" is three separate `if scanning` guards
# in three places, and forgetting a fourth is invisible until the instrument
# misbehaves. Here there is ONE tick, and each job is a `Task` that states its
# cadence and the modes it may run in. The suppression becomes an absence: a
# task whose modes exclude the current mode is not skipped, it simply is not due.
#
# NO Qt AND NO CLOCK. `now` is an argument to `tick()` and is passed on to every
# `fire`, so the whole schedule can be driven at fake time — an eight-second
# backstop tested without waiting eight seconds, a twenty-minute scan in
# microseconds. `tests/test_scheduler.py` fails if anything under core/ starts
# reading a clock of its own.
#
# ─── The order within one tick ────────────────────────────────────────────────
#
#   1. deferrals   — coalesced by name, snapshotted first
#   2. periodics   — in registration order
#   3. deadlines   — in registration order
#
# Deferrals first, because a deferral is work handed over from the PREVIOUS turn:
# it is a continuation of something that already happened, and running it first
# keeps it as close as it can be to the 0 ms single-shot it replaces. Anything
# else this tick then sees the finished result rather than a half-built one.
#
# Deadlines LAST, and that is the load-bearing half of this rule. v1 puts
# `_expire_sync` deliberately after the inbound poll — "so a dump that arrived on
# this very tick is applied before the wait for it is abandoned"
# (midi_link.py:1085-1088). A backstop is the last resort; everything that could
# still legitimately answer runs before anything gives up.
#
# Registration order within each group, rather than alphabetical or by deadline.
# It is the order the engine wrote down in one place, it is stable, and it does
# not silently permute when somebody renames a task.
#
# ─── What a missed period does, and does not, do ─────────────────────────────
#
# A periodic task fires AT MOST ONCE PER TICK and never pays back a debt. If the
# process was blocked for a second, a 10 ms task does not then fire a hundred
# times: its next due time is set from `now`, not from the due time it missed.
#
# THIS IS THE CLOCK-PULSE LESSON, in the one place it can be stated once. v1's
# pulse timer pushed 48 messages a second straight through every recall, and the
# fix was not only to stop it but to DROP what it missed: "a clock that catches
# up by firing forty at once is worse than one that missed them." It generalises,
# because every periodic here is a POLL — flush the queue, look for the device,
# ask what state it is in — and a poll only ever wants the latest answer. Three
# flushes in one tick send exactly what one sends; three idle polls ask a device
# for three ~650-message dumps back to back, which is the storm the rate limiter
# exists for.
#
# Ineligibility works the same way: a task that comes due in a mode it may not
# run in, or with its `when` predicate false, has its next due time advanced
# exactly as if it had fired. So the mode changing back does not release a burst.
#
# A DEADLINE IS THE EXCEPTION, and deliberately. If an armed deadline comes due
# while its task is ineligible, it is HELD, not dropped, and fires on the first
# eligible tick after. That is a backlog of exactly one — a deadline that fires
# is disarmed — and it is bounded on purpose: the whole point of a backstop is
# that something WILL be noticed, and silently dropping one is how an indicator
# comes to lie for the rest of the session.
#
# Re-arming after a fire is the caller's business, not this file's. The
# conversation decides whether an expiry gets a second chance, because only the
# conversation knows whether asking again is new information.
################################################################################

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial

from ..log import logger
from .modes import Mode

log = logger("midi")


def _always() -> bool:
    return True


@dataclass
class Task:
    """One scheduled job, and the conditions under which it may run.

    A task may be periodic (`period_s`), a one-shot deadline (`at`), or a
    deadline task registered dormant and armed later — which is what every
    backstop is. `at` is normally left None here and set through
    `Scheduler.arm()`; v1 expresses its three backstops three different ways, as
    a deadline field, a timestamp comparison and a deadline field again.
    """

    #: Unique. It is what `arm`, `disarm` and `defer` address, and what a log
    #: line names when this raises.
    name: str
    #: Called with `now`. Everything downstream takes its time as an argument,
    #: so passing it on is what keeps the whole engine drivable at fake time.
    fire: Callable[[float], None]
    #: Seconds between runs, or None for a task that only ever runs on a deadline.
    period_s: float | None = None
    #: Absolute deadline, or None when not armed.
    at: float | None = None
    #: The modes in which this may run. NORMAL only, unless stated: the default
    #: is the safe one, since a scan owns the instrument.
    modes: frozenset[Mode] = frozenset({Mode.NORMAL})
    #: A cheap precondition — "not browsing", "the device is here". Called at
    #: most once per due time. It must not have side effects and must not raise;
    #: one that raises is treated as False and said so in the log.
    when: Callable[[], bool] = _always

    #: When this periodic is next due. None until the first tick sees it, which
    #: is what makes a periodic run on the first tick it is eligible for rather
    #: than one period after construction.
    next_due: float | None = field(default=None, init=False, compare=False)


class Scheduler:
    """Runs tasks on one tick. No Qt, no clock, no threads."""

    def __init__(self) -> None:
        # Insertion-ordered, which IS the registration order the tick documents.
        self._tasks: dict[str, Task] = {}
        # name -> the zero-argument callable to run on the next tick. A dict, so
        # a second defer of the same name replaces the first rather than
        # queueing behind it.
        self._deferred: dict[str, Callable[[], None]] = {}

    # ── Registration ─────────────────────────────────────────────────────

    def add(self, task: Task) -> None:
        """Register a task. Names are unique.

        A duplicate name is refused rather than replacing the original: `arm`
        and `defer` address tasks by name, so a silent replacement would send
        somebody's backstop to a task they have never heard of.
        """
        if not task.name:
            raise ValueError("a task needs a name — arm(), disarm() and defer() "
                             "address it by name")
        if task.name in self._tasks:
            raise ValueError(f"a task named {task.name!r} is already registered")
        if task.period_s is not None and task.period_s <= 0:
            raise ValueError(f"{task.name}: period_s must be positive, "
                             f"not {task.period_s!r}")
        if not task.modes:
            raise ValueError(f"{task.name}: a task with no modes can never run")
        self._tasks[task.name] = task

    def __contains__(self, name: object) -> bool:
        return name in self._tasks

    # ── Deadlines ────────────────────────────────────────────────────────

    def arm(self, name: str, at: float) -> None:
        """(Re)set a deadline. Absolute time, not a delay — the caller has `now`
        and the constant, and a deadline that has been read back should say when
        it is, not how long ago it was set."""
        self._task(name, "arm").at = at

    def disarm(self, name: str) -> None:
        """Cancel a deadline. Harmless if it was not armed — the answer to
        "stop waiting" is the same either way."""
        self._task(name, "disarm").at = None

    def armed(self, name: str) -> float | None:
        """The deadline this task is waiting on, or None."""
        return self._task(name, "armed").at

    def _task(self, name: str, verb: str) -> Task:
        try:
            return self._tasks[name]
        except KeyError:
            raise KeyError(
                f"cannot {verb} {name!r}: no such task. Registered: "
                f"{sorted(self._tasks)}") from None

    # ── Deferral ─────────────────────────────────────────────────────────

    def defer(self, name: str, fn: Callable[[], None]) -> None:
        """Run `fn` on the next tick, at most once however often this is called.

        This is v1's 0 ms `_patch_later` single-shot (midi_link.py:127-130), and
        the coalescing is the point: the patch build is the most expensive thing
        the seed does, and a double-tap through the browser used to queue two of
        them where the first result was already being thrown away.

        LAST ONE WINS, the same rule as the parameter queue: these are coalesced
        values and the newest is the one anybody wants.

        Deferring from inside a task runs on the NEXT tick, not this one — the
        pending set is snapshotted before any of it runs — so a task that defers
        itself cannot spin the tick.

        Not mode-filtered, deliberately. A deferral is not a policy decision; it
        is a continuation of one already taken, by a caller who was allowed to
        take it. Re-deciding at fire time under a mode that caller never saw
        would silently drop work with no other path to run on.
        """
        self._deferred[name] = fn

    def deferred(self, name: str) -> bool:
        """Is this continuation waiting to run on the next tick?

        FOR SEQUENCING AND NOT FOR POLLING. One deferral may need to land after
        another — `reading-off` after `patch-build`, so the indicator saying
        *this is not current yet* outlives the build of the last thing it was
        reporting on — and a caller has to be able to ask whether there is
        anything to queue behind. Deferrals run in insertion order, so asking
        this and then deferring is the whole of the mechanism; nothing has to
        name a delay.
        """
        return name in self._deferred

    # ── The tick ─────────────────────────────────────────────────────────

    def tick(self, now: float, mode: Mode) -> None:
        """Run everything due at `now`. See the header for the order."""
        # Snapshotted, so anything deferred by what runs below lands next tick.
        pending, self._deferred = self._deferred, {}
        for name, fn in pending.items():
            self._run(f"{name} (deferred)", fn)

        fired: set[str] = set()

        for task in list(self._tasks.values()):
            if task.period_s is None:
                continue
            if task.next_due is None:
                # First sight of it: due immediately, so a periodic runs on the
                # first tick it is eligible for rather than one period after the
                # engine was built.
                task.next_due = now
            if now < task.next_due:
                continue
            # Advanced from `now` and BEFORE the eligibility test, so a task that
            # may not run loses that occurrence instead of banking it.
            task.next_due = now + task.period_s
            if not self._eligible(task, mode):
                continue
            fired.add(task.name)
            self._run(task.name, partial(task.fire, now))

        for task in list(self._tasks.values()):
            if task.at is None or now < task.at:
                continue
            if not self._eligible(task, mode):
                continue            # HELD, not dropped. See the header.
            if task.name in fired:
                # Both a period and a deadline came due on the same tick. Fire
                # once and leave the deadline armed for the next one; nothing
                # gains from running the same job twice a millisecond apart.
                continue
            task.at = None          # a deadline that fires is disarmed
            self._run(task.name, partial(task.fire, now))

    def _eligible(self, task: Task, mode: Mode) -> bool:
        if mode not in task.modes:
            return False
        try:
            return bool(task.when())
        except Exception:
            log.exception("task %r: its `when` predicate raised; treating it as "
                          "not runnable", task.name)
            return False

    @staticmethod
    def _run(name: str, call: Callable[[], None]) -> None:
        """Run one job, and do not let it take the rest of the tick with it.

        v1 got this isolation for free from having five separate QTimers: a
        throwing `_on_idle_tick` could not stop `_on_flush`, because Qt calls
        each slot in its own turn of the event loop. Collapsing them into one
        loop would lose that silently — one traceback out of the idle poll and
        the flush, the hotplug scan and every backstop stop running, which on a
        panel that IS the X session reads as the whole appliance going catatonic.
        So it is caught here, and it is LOUD: the traceback goes to the log with
        the task's name on it.
        """
        try:
            call()
        except Exception:
            log.exception("scheduled task %r raised; the rest of the tick "
                          "continues", name)
