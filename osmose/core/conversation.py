################################################################################
# conversation.py — what the instrument was asked, and what it has answered.
#
# This replaces v1's fourteen flags and its 180-line `_apply_dump`
# (midi_link.py:533-713). Every one of those flags was a memo about an exchange
# in progress, kept next to the code that happened to need it, and set by hand
# at whichever call site remembered: `_wanted`, `_leftover`, `_await_until`,
# `_await_name`, `_retried`, `_clean_recall`, `_recalled`, `_recalled_at`,
# `_applied_at`, `_dropped`, `_reported_at`, `_scanner is not None`,
# `Bridge._syncing`, `Bridge._browsing`. Written down as one machine they are
# four facts: which mode we are in, what we are waiting for, what was already on
# the wire when we asked, and when we last applied anything.
#
# IT IS PURE. No I/O, no Qt, no clock — `now` is an argument to everything that
# needs one, which is what makes an eight-second backstop testable in
# microseconds and the whole transition table testable with no instrument. It
# DECIDES; the engine acts on the decision.
#
# ─── The three questions it separates ────────────────────────────────────────
#
#   Mode   WHO OWNS THE INSTRUMENT       — modes.py, shared with the scheduler
#   Phase  WHAT WE ARE WAITING FOR       — here, because only this file moves it
#   Wait   THE PARTICULARS OF ONE ASK    — the slot, the predicted name, the
#                                          horizon, the deadline
#
# v1 conflates the first two: `self._scanner is not None` is tested in five
# places, three of which are really asking "may I transmit" and two "may I
# apply".
#
# ─── The horizon, which is the point of the whole design ─────────────────────
#
# A DUMP ANSWERS THE QUESTION THAT WAS ASKED BEFORE IT STARTED. The idle poll
# asks for one every ten seconds, a dump takes ~1.4 s, and browsing the preset
# list does not count as touching the panel — so a recall regularly lands inside
# a dump already on the wire, and that dump describes the preset being LEFT.
# Applying it put the old name and labels back over the panel, turned the
# reading indicator off while nothing on screen was current, and armed the rate
# limiter against the config that did answer.
#
# So every question records `horizon = collector.current_capture_id`, READ
# BEFORE THE QUESTION GOES OUT, and any dump whose `capture.id <= horizon` was
# already being collected at that moment. It cannot be the answer — by
# arithmetic on two integers, not by a boolean somebody remembered to set.
#
# THE WORD "BEFORE" IS LOAD-BEARING. A recall does not open a capture, so
# reading the horizon late happens to work for one; `request_dump()` opens the
# answering capture SYNCHRONOUSLY and returns its id, so a horizon read after
# that call is the answer's own id and the comparison throws away the very dump
# it asked for. This file only consumes horizons it is handed, but a caller
# reading these docstrings must not be left with the wrong habit: read it first,
# everywhere, or take one off the id `request_dump` hands back.
#
# ─── What is certain and what is a guess ─────────────────────────────────────
#
# WHERE A DUMP CAME FROM IS KNOWABLE; WHAT IT CALLS ITSELF IS A PREDICTION. The
# seed looks the slot up in the database to fill the panel ahead of the device,
# so the answer's name is known before it arrives — but that prediction is
# absent for an unscanned slot and wrong for a preset renamed on the instrument
# since. So, exactly v1's epistemology (midi_link.py:318-333):
#
#   CERTAIN PROVENANCE MAY DISCARD A DUMP.
#   A PREDICTED NAME MAY ONLY END OR EXTEND A WAIT, NEVER DISCARD ONE.
#
# ...and a leftover that DOES name the expected preset is still the answer. That
# is the rescue for a collector that swallowed the announcement behind the
# leftover (midi_link.py:571-574).
################################################################################

from dataclasses import dataclass
from enum import Enum, Flag, auto

from ..log import logger
from ..store.presets import Source
from ..wire.collector import CaptureInfo
from ..wire.dump import Dump
from ..wire.haken import Stream
from .modes import Mode
from .observations import RecordInstruction
from .timing import READ_PATIENCE_S, STORM_WINDOW_S, SYNC_PATIENCE_S

log = logger("midi")


class Phase(Enum):
    """What the surface is waiting for."""

    #: Nothing is outstanding. Whatever arrives was volunteered by the device.
    IDLE = "idle"
    #: A recall has gone out and nothing has come back yet.
    RECALL_SENT = "recall sent"
    #: ...the ~20-message announcement has landed, the ~650-message config has
    #: not. TWO PHASES RATHER THAN ONE, because the announcement is a real event
    #: with a real consequence: it carries the name, so the name may be applied,
    #: and it carries nothing else, so the reading indicator must stay lit
    #: across the gap. v1 gets this right by testing `substantive`
    #: (midi_link.py:678); making it structural is worth it because the failure
    #: it prevents — the announcement spending `_wanted` and leaving the config
    #: subject to the 2 s rate limit — cost the panel ten seconds of lag and
    #: took two attempts to diagnose.
    RECALL_ANNOUNCED = "recall announced"
    #: A dump was asked for and somebody is watching for it.
    RESYNC_SENT = "resync sent"
    #: A dump was asked for by the idle poll. Nobody is watching. See §4.7.
    POLL_SENT = "poll sent"

    def __str__(self) -> str:
        return self.value


#: The phases somebody is watching an answer for. A foreground wait lights the
#: reading indicator, and exempts from the storm limiter every dump admitted
#: while it is outstanding — not merely the one that answers it. The wider
#: scope is deliberate and it is v1's: a substantive dump naming some OTHER
#: preset does not end the wait, and it must still be applied rather than
#: dropped, because the device is the authority on what it is playing. The
#: exemption is spent by the transition to IDLE, not by any particular dump.
#: A background wait does neither.
FOREGROUND = frozenset({Phase.RECALL_SENT, Phase.RECALL_ANNOUNCED,
                        Phase.RESYNC_SENT})

#: The phases in which we know the ADDRESS of the preset that is loading. It is
#: the only case where an incoming dump's slot is known at all — a dump never
#: says where it came from, the only ccBankH in one being 126, the edit buffer.
RECALLING = frozenset({Phase.RECALL_SENT, Phase.RECALL_ANNOUNCED})


class Verdict(Enum):
    """What is to be done with one dump."""

    APPLY = "apply"
    #: It was already being collected when the question went out, so it
    #: describes the preset we have just left.
    DISCARD_LEFTOVER = "discard: leftover"
    #: The device is dumping faster than the panel can usefully be repainted.
    DISCARD_STORM = "discard: storm"
    #: A scan owns the instrument and every one of its 640 recalls makes the
    #: device volunteer one of these.
    DISCARD_SCAN = "discard: scan"

    def __str__(self) -> str:
        return self.value

    @property
    def applies(self) -> bool:
        return self is Verdict.APPLY


class Facet(Flag):
    """What a dump is PERMITTED TO OVERWRITE.

    NOT the same set as the staleness facets, which say what the panel must
    HIDE while it does not know. `SLIDER` and `PATCH` appear here and not there
    because they have no independent stale rendering — the slider link rides on
    the values, and the patch detail is a modal that is shut.
    """

    NONE = 0
    NAME = auto()
    VALUES = auto()
    LABELS = auto()
    INFO = auto()
    SLIDER = auto()
    RIBBON = auto()
    PATCH = auto()


class ExpiryAction(Enum):
    """What a wall-clock backstop firing means."""

    #: Ask the device once more. The wait continues on a fresh deadline.
    RETRY = "retry"
    #: Stop waiting. The conversation is back at IDLE.
    GIVE_UP = "give up"

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True)
class Expiry:
    """A wait that ran out of patience.

    **EXPIRED IS DELIBERATELY NOT A PHASE.** Expiry is a TRANSITION, with the
    deadline that expired carried here as data. A resting "expired" state is a
    state that can be entered and then not left, which is precisely the failure
    the backstop exists to prevent — an indicator that lies once is not believed
    again (midi_link.py:63-73).
    """

    action: ExpiryAction
    #: The phase the wait was in when it expired. Gone from the machine by the
    #: time the engine reads this, on GIVE_UP.
    phase: Phase
    #: The deadline that passed — not `now`. A log line should say when the
    #: promise was made, not how late the reader is.
    deadline: float
    #: Whether anybody was watching. Only a foreground expiry is worth telling
    #: the user about; a background poll going unanswered is not news.
    foreground: bool
    reason: str


@dataclass(frozen=True)
class Decision:
    """What `admit` decided about one dump, and why.

    `reason` is a field rather than something the caller composes because the
    debug line at midi_link.py:620-631 is the single most useful diagnostic in
    the project — it is what turns "why did the panel do that" into one line —
    and its content is entirely determined by the decision. Building it where
    the decision is made means it cannot drift from the decision, and it means a
    test can assert on the sentence a user would read.
    """

    verdict: Verdict
    #: Empty unless APPLY.
    facets: Facet
    #: Whether this dump concluded the exchange that was outstanding, returning
    #: the conversation to IDLE. NOT the same as "put the reading indicator
    #: out": a background poll's wait ends here too, and it was never lit. Ask
    #: `Conversation.reading` for that — before and after, and act on the
    #: difference.
    ends_wait: bool
    #: What the store should be told, or None when this dump is not a statement
    #: worth filing. See `Conversation._instruction`.
    record: RecordInstruction | None
    #: The pre-formatted one-line debug log.
    reason: str

    @property
    def applied(self) -> bool:
        return self.verdict.applies


@dataclass
class Wait:
    """One question put to the instrument, and everything needed to recognise
    its answer."""

    phase: Phase
    #: Where the recall was sent, or None — a resync and the idle poll ask about
    #: whatever is loaded, and a dump never says where it came from.
    slot: tuple[int, int] | None
    #: What the database says lives in that slot; "" when it had no prediction.
    #: A GUESS, and only ever used to end or extend this wait.
    predicted_name: str
    #: `collector.current_capture_id` as read BEFORE the question went out.
    horizon: int
    #: The wall-clock backstop. Anything that waits on the instrument needs one.
    deadline: float
    #: When the question went out, so every line after it can say how long the
    #: panel has been showing the wrong thing. v1's `_recalled_at`
    #: (midi_link.py:95): every complaint about this path is really a statement
    #: about elapsed time.
    sent_at: float
    #: Whether this wait has already had its one second chance.
    retried: bool = False
    #: RECALL_* only: nothing has been touched since the recall, so what the
    #: device reports is this preset AS IT LOADS rather than as somebody left
    #: it. Cleared by `note_user_send`, spent by the dump that ends the wait.
    clean: bool = False

    @property
    def foreground(self) -> bool:
        return self.phase in FOREGROUND

    def names_the_awaited(self, dump: Dump) -> bool:
        """Whether this dump says it is about the preset that was recalled.

        False whenever there is no prediction, which is what keeps a prediction
        from ever discarding anything: the leftover clause tests THIS, and an
        absent prediction must not make a dump look like somebody else's.
        """
        awaited = self.predicted_name.strip().lower()
        return bool(awaited) and (dump.preset_name or "").strip().lower() == awaited

    def answered_by(self, dump: Dump) -> bool:
        """Whether this dump is the one this wait is lit for.

        With no prediction, any dump answers — which is what this did before
        there was anything to compare against, and what a resync and the idle
        poll always do.
        """
        return not self.predicted_name.strip() or self.names_the_awaited(dump)


@dataclass(frozen=True)
class PendingRead:
    """One channel-2 no-op that has gone out, and what would answer it."""

    param_id: str
    cc: int
    sent_at: float
    #: The wall-clock backstop. An echo that never arrives must not leave an
    #: entry outstanding for the session.
    deadline: float


class PendingReads:
    """The reads that are out, keyed by parameter. A TABLE, NOT PHASES.

    `Phase` answers *what preset are we waiting to hear about*, and there is
    exactly one of that at a time. A read is not a question about a preset — it
    is a question about one value, and twenty-five of them can be outstanding at
    once. Folding them into the enum would put two unrelated state machines in
    one variable and make the transition table their product.

    Four rules, each of which is one of this project's existing traps arriving
    somewhere new:

    KEYED BY `param_id`, CORRELATED BY CC. `Dump.ch1_cc` and `Dump.ch16_cc` are
    keyed by CC number, which is why twenty-five patch points once stacked on
    one key and why the extended macro banks still collapse last-wins. A table
    keyed by CC is that shape again. It happens to be unambiguous today — none
    of the 25 readable parameters is an extended macro, so no two share a CC —
    and keying by id makes it unambiguous by construction rather than by luck.

    AT MOST ONE READ OUTSTANDING PER CC. A second no-op for a CC already
    awaiting an echo cannot be told from the first one's answer, so `sent`
    refuses rather than stacking.

    A TOUCH CANCELS A READ. An echo answering a question asked *before* the user
    moved that control is stale by the time it lands, and applying it would drag
    the knob backwards under a finger.

    AN ECHO ARRIVING WHILE A CAPTURE IS OPEN BELONGS TO THE DUMP. It is
    indistinguishable from the 86 channel-1 CCs a dump carries anyway, it has
    already been appended to that burst, and if the burst turns out to be a
    leftover it is discarded with it. Admitting it as an answer as well would
    count one message twice.
    """

    def __init__(self) -> None:
        self._reads: dict[str, PendingRead] = {}

    def __len__(self) -> int:
        return len(self._reads)

    def __contains__(self, param_id: object) -> bool:
        return param_id in self._reads

    @property
    def outstanding(self) -> tuple[PendingRead, ...]:
        return tuple(self._reads.values())

    def sent(self, param_id: str, cc: int, now: float) -> bool:
        """Record that a read has gone out. False if one already had."""
        if any(read.cc == cc for read in self._reads.values()):
            return False
        self._reads[param_id] = PendingRead(param_id=param_id, cc=cc,
                                            sent_at=now,
                                            deadline=now + READ_PATIENCE_S)
        return True

    def answered(self, cc: int, collecting: bool) -> str | None:
        """The parameter this echo answers, or None.

        None covers all three ways an echo is not an answer: no read is
        outstanding for that CC, it arrived inside a collection, or the user has
        since moved that control. `ccLoopDetect` (CC 82) rides along with some
        echoes on both channels, which is why this matches on the CC NUMBER and
        why nothing anywhere takes "the next message that arrives".
        """
        if collecting:
            return None
        for read in self._reads.values():
            if read.cc == cc:
                del self._reads[read.param_id]
                return read.param_id
        return None

    def cancel(self, param_id: str) -> bool:
        """The user touched it. Returns whether there was one to cancel."""
        return self._reads.pop(param_id, None) is not None

    def expire(self, now: float) -> tuple[PendingRead, ...]:
        """Drop every read whose deadline has passed, and hand them back.

        Expiry is dropping the entry and saying so. THERE IS NOTHING TO RETRY —
        the next sweep is ten seconds away and says everything this one would
        have.
        """
        gone = tuple(read for read in self._reads.values()
                     if now >= read.deadline)
        for read in gone:
            del self._reads[read.param_id]
        return gone

    def clear(self) -> None:
        """Nothing outstanding can be answered any more."""
        self._reads.clear()

    @property
    def next_deadline(self) -> float | None:
        """The soonest deadline, so one armed task covers the whole table."""
        return min((read.deadline for read in self._reads.values()), default=None)


class Conversation:
    """The one place that knows what the instrument was asked and what it owes."""

    def __init__(self, mode: Mode = Mode.NORMAL) -> None:
        self.mode = mode
        self._wait: Wait | None = None
        # The cheap tier's outstanding questions. SEPARATE FROM `_wait` and
        # deliberately so — see PendingReads.
        self._reads = PendingReads()
        # When a substantive dump was last APPLIED — the storm limiter's clock.
        # -inf so the first one is never held back.
        self._applied_at = float("-inf")
        # What the limiter has turned away since the `storm-report` task last
        # asked. v1's `_dropped` (midi_link.py:102).
        self._dropped = 0
        # WHETHER ANYTHING HAS BEEN TOUCHED SINCE THE PRESET'S NAME LAST
        # CHANGED — by front panel or by our own recall alike. See
        # `identity_changed` and `clean_since_identity`. Starts True: nothing
        # has been touched before the first identity this session has seen.
        self._clean_since_identity = True

    # ── What the engine reads ────────────────────────────────────────────

    @property
    def phase(self) -> Phase:
        return Phase.IDLE if self._wait is None else self._wait.phase

    @property
    def wait(self) -> Wait | None:
        """The outstanding question, or None.

        Handed out whole because the engine needs the deadline to arm its
        backstop task and the slot to seed from. Do not mutate it: every
        transition in this file is a method, and one written at a call site is
        the fourteen flags coming back.
        """
        return self._wait

    @property
    def reading(self) -> bool:
        """Whether the READING DEVICE indicator should be lit.

        v1's `Bridge._syncing`, which was an attribute somebody set from two
        places and cleared from three. Derived here, so it cannot disagree with
        the phase — and a background poll cannot light it, because POLL_SENT is
        not a foreground phase. The indicator means *this is NOT current yet*;
        putting it out early is worse than never lighting it, and a poll is
        something the user did not ask for and should not see.
        """
        return self._wait is not None and self._wait.foreground

    @property
    def last_applied_at(self) -> float:
        """When a substantive dump was last applied. The storm limiter's clock."""
        return self._applied_at

    @property
    def dropped(self) -> int:
        return self._dropped

    def take_dropped(self) -> int:
        """How many dumps the limiter has turned away, and reset the count.

        For the `storm-report` task, which says it out loud every ten seconds
        rather than per dump: the symptom — every control on the panel twitching
        several times a second — reads as broken hardware, so it has to be
        findable in the log, but one line per dropped dump would be its own
        flood. The per-dump line is the `Decision.reason`, at debug.
        """
        dropped, self._dropped = self._dropped, 0
        return dropped

    # ── Questions going out ──────────────────────────────────────────────

    def recall_sent(self, slot: tuple[int, int], predicted_name: str,
                    horizon: int, now: float) -> None:
        """A preset recall has gone out. Arm the wait for what it provokes.

        FROM ANY PHASE, and that is the double tap. Changing your mind must stay
        possible — `select_preset` already treats a second recall as replacing
        the first rather than being blocked by it (osmose.py:236-240) — and the
        horizon RISES, which retroactively converts the first recall's answer
        into a leftover. In v1 the double tap needed a special case; here it is
        not a case at all, it is what the general rule already does.

        `horizon` must have been read BEFORE the recall was sent. A recall does
        not open a capture, so late is harmless here — but see the header: it is
        fatal for a solicited dump, and the two paths should not differ by where
        a reader has to notice a subtlety.

        Nothing here polices the mode. A recall during a scan is the engine's
        refusal to make, because it is a question about transmitting.
        """
        self._wait = Wait(phase=Phase.RECALL_SENT, slot=slot,
                          predicted_name=predicted_name or "", horizon=horizon,
                          deadline=now + SYNC_PATIENCE_S, sent_at=now,
                          # From here until the answering dump lands, whatever
                          # the device reports is this preset as it loads.
                          # Nothing has touched it yet.
                          clean=True)

    def resync_sent(self, foreground: bool, horizon: int, now: float) -> None:
        """A dump has been asked for.

        `foreground` is the user asking — the reading indicator lights, and the
        answer is exempt from the storm limiter. `foreground=False` is the idle
        poll, which is none of those things.

        A BACKGROUND POLL NEVER DISPLACES AN OUTSTANDING WAIT. Its own predicate
        (§4.7) requires `phase is IDLE`, so this cannot happen from the engine;
        if it ever does, the foreground wait is what somebody is watching and it
        keeps the machine. Said out loud rather than swallowed, because a poll
        that quietly did nothing is exactly the kind of write-that-looks-like-it-
        happened this project keeps finding.
        """
        if not foreground and self._wait is not None:
            log.warning("an idle poll went out while %s was outstanding; "
                        "keeping the wait somebody is watching", self._wait.phase)
            return
        self._wait = Wait(
            phase=Phase.RESYNC_SENT if foreground else Phase.POLL_SENT,
            # A resync asks about whatever is loaded, so there is no address and
            # no name to check the answer against — unlike a recall, which knows
            # which preset it asked for.
            slot=None, predicted_name="", horizon=horizon,
            deadline=now + SYNC_PATIENCE_S, sent_at=now)

    # ── The cheap tier: one value, two messages ──────────────────────────
    # A read is not a question about which preset is loaded, so none of it
    # touches `Phase`. These four delegate to `PendingReads`, which is where the
    # reasoning is; they are on this class because this is the one object that
    # knows what the instrument was asked.

    def read_sent(self, param_id: str, cc: int, now: float) -> bool:
        """A channel-2 no-op has gone out. False if one already had for that CC."""
        return self._reads.sent(param_id, cc, now)

    def admit_echo(self, cc: int, collecting: bool) -> str | None:
        """The parameter this channel-1 echo answers, or None.

        (§4.7 of the design gives this a `value` and a `now` besides. Neither is
        consulted: the caller already holds the value and has somewhere to put
        it, and the deadline is the backstop's business — an echo that arrives
        is an answer whenever it arrives, and being briefly late is not a reason
        to throw away the only cheap statement the device makes. Two parameters
        that exist only to be ignored read as though a rule lives here that does
        not.)
        """
        return self._reads.answered(cc, collecting)

    def cancel_read(self, param_id: str) -> bool:
        """The user touched this control. `note_user_send` at parameter
        granularity: an echo answering a question asked before the finger landed
        would drag the knob backwards under it."""
        return self._reads.cancel(param_id)

    def expire_reads(self, now: float) -> tuple[PendingRead, ...]:
        return self._reads.expire(now)

    @property
    def reads(self) -> PendingReads:
        """The table itself, for the engine's backstop and for assertions."""
        return self._reads

    # ── Things that happen to a wait ─────────────────────────────────────

    def note_user_send(self) -> None:
        """Somebody touched a control.

        Whatever the device reports from now on is no longer this preset AS IT
        LOADS. A cached snapshot has to mean "what you get when you recall
        this", or recalling it would restore somebody's half-hour-old tweak and
        the dump would then contradict it 1.4 s later (midi_link.py:1004).

        As a field on the `Wait` this is STRUCTURALLY scoped to one recall,
        where v1's `_clean_recall` was scoped by hand. `_clean_since_identity`
        is the SAME fact at the WIDER scope `wiring.py`'s RESET baseline
        needs — see `identity_changed` — so it is cleared here too, on the
        one call every edit path already makes, rather than at a second site
        that could fall out of step with this one.
        """
        self._clean_since_identity = False
        if self._wait is not None:
            self._wait.clean = False

    def identity_changed(self) -> None:
        """The preset's name just changed — by front panel or by our own
        recall alike.

        Called from the SAME comparison the engine already makes to decide
        whether to publish `PresetIdentity` at all (`Engine._publish_identity`)
        — never inferred from a `Wait`, because a front-panel change and a
        seed's own prediction create none. Whatever the device reports about
        the matrix from here counts as the new preset's own state — the
        seeded snapshot, or the answering configuration, whichever `Ribbon`
        arrives first — until `note_user_send` says a control was touched
        first. `wiring.py`'s RESET baseline reads `clean_since_identity`
        instead of re-deriving this from an unbounded latch of its own.
        """
        self._clean_since_identity = True

    @property
    def clean_since_identity(self) -> bool:
        """Whether anything has been touched since the preset's name last
        changed. See `identity_changed`.

        `Wait.clean` answers the narrower question "has anything been
        touched since I asked for THIS slot" and does not exist outside a
        recall's own phases — a front-panel change and a seed's own
        prediction create no `Wait` at all. This is the fact `wiring.py`
        needs instead, and it holds regardless of whether a `Wait` exists.
        """
        return self._clean_since_identity

    def scan_started(self) -> None:
        """A scan owns the instrument from here.

        THE OUTSTANDING WAIT GOES WITH IT. Every dump is now DISCARD_SCAN, so a
        wait that survived into a scan is a wait nothing can answer: it would
        hold the reading indicator lit for the twenty minutes the panel spends
        showing scan progress, and then expire into a retry for a question
        nobody remembers asking. v1 leaves it armed and merely skips
        `_expire_sync` while scanning (midi_link.py:1080-1088), which is the
        same decision made by omission.

        THE PENDING READS GO TOO, for the identical reason one level down. A
        scan is 640 recalls and ~20 minutes; an echo cannot survive that, and an
        entry that cannot be answered is exactly what the deadline exists to
        stop accumulating.
        """
        self.mode = Mode.SCANNING
        self._wait = None
        self._reads.clear()

    def scan_finished(self) -> None:
        """The scanner has stopped. Mode is set in one place and cleared in one."""
        self.mode = Mode.NORMAL

    def device_lost(self) -> None:
        """The instrument has gone away. Nothing outstanding can be answered.

        The mode is deliberately NOT touched: SCANNING is set by `begin_scan`
        and cleared on the scanner reporting finished, nowhere else, and a cable
        pulled mid-scan ends the scan through that path.
        """
        self._wait = None
        self._reads.clear()

    # ── The admission of one dump ────────────────────────────────────────

    def admit(self, dump: Dump, capture: CaptureInfo, now: float) -> Decision:
        """What to do with a finished dump. The whole transition table.

        Clause order is not arbitrary. Scan ownership outranks everything;
        provenance is certain, so it is decided before anything derived from the
        dump's contents; the storm limiter is asked only about dumps that would
        otherwise be applied, and only about substantive ones.
        """
        told_text = Stream.CON_TEXT in dump.streams_seen
        told_matrix = Stream.MAT_POKE in dump.streams_seen

        # ─── `substantive` MEANS "THIS IS THE CONFIGURATION" ─────────────
        #
        # It was `told_text or told_matrix`, in both versions, on a premise
        # written out at length in v1 (midi_link.py:588-613) and repeated in
        # `_facets` below: *"Twenty messages cannot hold the control text"*.
        #
        # THE INSTRUMENT DISAGREES. `recall-double-burst-b30p07.json` (off the tree since 2026-09-28: the private osmose-data repository's fixtures/, and git history), burst 0
        # — 28 messages, streams [0, 1] — carries `s_ConText`. What it carries
        # is a TRUNCATED one:
        #
        #     announcement   'C=CL_PA_FM_LP_SE'
        #     config         'i=timbre_timbre ii=fmAmt_fmAmt ... A=G.Bonneau'
        #
        # the tags and nothing else. No macro labels, no author. That is worse
        # than carrying none, because it passes every guard written as "did it
        # tell us the text?" while holding almost nothing — so the announcement
        # counted as substantive and, one dump per preset change:
        #
        #   * ARMED THE STORM LIMITER against the config behind it, which was
        #     then dropped rather than deferred. Measured on the panel
        #     2026-08-01 22:09: a change to 'aplassian' announced at :13, its
        #     config discarded at :14, and the surface showed the new NAME over
        #     the previous preset's VALUES until the idle poll fetched it again
        #     at 22:10:15 — sixty-two seconds;
        #   * ended the wait, putting the reading indicator out while nothing on
        #     screen was current;
        #   * was filed as the preset's state, which is the 172-byte stub where
        #     a real dump is 2,615;
        #   * wiped the six macro labels and the author, and blanked the badge.
        #
        # The config is identified by the stream only IT carries: `s_Mat_Poke`.
        # Every config burst in all four corpus captures has stream 20 and no
        # announcement has it, and the live log agrees — announcements [0, 1],
        # configs [0, 1, 5, 6, ..., 20].
        substantive = told_matrix
        wait = self._wait

        if self.mode is Mode.SCANNING:
            # Every one of a scan's 640 recalls makes the device volunteer a
            # dump nobody asked for. Applying those repainted the surface 640
            # times and armed the rate limiter against the dumps the scanner WAS
            # waiting for (midi_link.py:539-549). The scanner reads what it
            # asked for through its own path, so nothing is lost.
            return self._discard(Verdict.DISCARD_SCAN, dump, wait, now,
                                 substantive, told_text, told_matrix,
                                 "ignored: a scan owns the instrument")

        # A DUMP THAT WAS ALREADY ON ITS WAY CANNOT ANSWER A QUESTION ASKED
        # AFTER IT STARTED. The one staleness signal that is CERTAIN rather than
        # likely, and in v2 it is arithmetic: the capture was open when the
        # horizon was read, so it was opened by something else.
        #
        # Dropped rather than applied-and-not-believed, which was the other
        # candidate: every facet of it is wrong for the moment it lands, so
        # applying it showed the preset just left for the second and a half
        # until the real config arrived. The name check is the one rescue — a
        # dump naming the preset we asked for IS the answer, whatever provoked
        # it, and that is what saves us when the collector swallowed the
        # announcement behind the leftover.
        if wait is not None and capture.id <= wait.horizon \
                and not wait.names_the_awaited(dump):
            return self._discard(
                Verdict.DISCARD_LEFTOVER, dump, wait, now, substantive,
                told_text, told_matrix,
                "ignored: capture %d was already being collected at horizon %d, "
                "so it describes the preset we have just left"
                % (capture.id, wait.horizon))

        # `_wanted` IS DERIVED, AND THIS IS THE WHOLE OF IT. It existed to keep
        # a dump the user is waiting for out of the rate limiter; that is
        # "a foreground wait is outstanding", which the phase already knows.
        # The exemption is spent by the transition to IDLE below.
        #
        # AN ANNOUNCEMENT CANNOT SPEND IT, because `substantive` now means
        # "carries the configuration" and an announcement does not. That is the
        # thirteen-second bug — and it DID recur, for the whole of Stage A and
        # both of v1's lifetimes, because the old definition asked whether the
        # dump had mentioned the control text and an announcement mentions a
        # truncated one. The arming is written once, next to the condition that
        # decides `substantive`, so there is one place to be wrong about it and
        # `test_corpus_conversation.py` now drives that place from the wire.
        exempt = wait is not None and wait.foreground
        if substantive and not exempt \
                and now - self._applied_at < STORM_WINDOW_S:
            self._dropped += 1
            return self._discard(
                Verdict.DISCARD_STORM, dump, wait, now, substantive,
                told_text, told_matrix,
                "ignored: %.2fs since the last applied dump, minimum is %.2fs"
                % (now - self._applied_at, STORM_WINDOW_S))

        if substantive:
            self._applied_at = now

        answered = wait is not None and wait.answered_by(dump)
        # THE WAIT IS OVER ONLY WHEN THE STATE HAS ARRIVED, and only when it is
        # the state that was asked for. An announcement says which preset is
        # coming, not what it holds, so the indicator stays lit across the gap
        # between the two bursts; and a substantive dump naming a DIFFERENT
        # preset is somebody else's answer, so it does not end this wait either
        # — see `_outcome` for why it is still applied.
        ends_wait = bool(answered and substantive)
        record = self._instruction(dump, wait, ends_wait, substantive)
        outcome = self._outcome(dump, wait, answered, substantive, ends_wait)

        if ends_wait:
            # The exemption and `clean` are spent here, together, by the one
            # transition that means "the thing we asked for has arrived".
            self._wait = None
        elif answered and not substantive and wait.phase is Phase.RECALL_SENT:
            wait.phase = Phase.RECALL_ANNOUNCED

        return Decision(
            verdict=Verdict.APPLY,
            facets=self.facets_for(dump),
            ends_wait=ends_wait,
            record=record,
            reason=self._line(dump, wait, now, substantive, told_text,
                              told_matrix, outcome))

    # ── "A dump is a PARTIAL statement", in one function ─────────────────

    @staticmethod
    def facets_for(dump: Dump) -> Facet:
        """What this dump is entitled to overwrite.

        A preset change sends TWO transmissions: a ~20-message ANNOUNCEMENT
        carrying the name, then the ~650-message config a second or two later.
        The announcement DOES carry `s_ConText` — measured, 28 messages of it —
        but a truncated one holding the tags and neither the six macro labels
        nor the author. Applying an announcement whole wiped all six macro
        names, the author and the mod-slider link, AND armed the rate limiter
        against the real config behind it, which was then dropped rather than
        deferred. The panel waited for the idle poll: thirteen seconds, and on
        2026-08-01 sixty-two.

        So each facet is guarded on the stream that carries it. Values are
        already safe: `apply` merges and `values_from_dump` only reports what it
        saw, so VALUES is unconditional.

        RIBBON AND PATCH ARE GUARDED ON `substantive` AND NEVER ON
        `dump.cells`. This is the subtlest rule in the project and reading it
        wrong produces code that looks right. The EaganMatrix's patch points do
        not travel in a stream at all — they arrive as bare channel-16 CCs,
        `ccRow` (40) and `ccCol` (41) acting as a CURSOR that persists between
        messages, with `ccMatVal` (44) committing the cell they point at. So
        `streams_seen` can never speak for them and there is no `told_cells` to
        test. Guarding on `dump.cells` instead reads perfectly and is wrong: a
        preset whose matrix is genuinely EMPTY would then never clear the badge,
        and would wear the previous preset's insignia for as long as it is
        loaded. A dump that carried the config is the authority on the patch
        WHETHER OR NOT IT FOUND ANYTHING IN IT — no cells is a real answer, and
        it should be drawn as sixty-one dark stripes.

        The announcement is still excluded, which was the original point: twenty
        messages carry no patch, and blanking the badge for the second between
        the two bursts is the same flicker the text guard exists to prevent.
        """
        told_text = Stream.CON_TEXT in dump.streams_seen
        # THE CONFIG, as opposed to the announcement. See `admit`: an
        # announcement carries a truncated `s_ConText` — the tags, no macro
        # labels, no author — so "did it tell us the text?" is not the question.
        # "Is this the ~650-message statement?" is, and `s_Mat_Poke` is what
        # answers it.
        config = Stream.MAT_POKE in dump.streams_seen

        facets = Facet.VALUES
        if (dump.preset_name or "").strip():
            facets |= Facet.NAME
        # The text guard SURVIVES and is now ANDed with the config: a config
        # that somehow carried no ConText must still not blank the labels, which
        # is what the per-stream rule was always for.
        if told_text and config:
            facets |= Facet.LABELS | Facet.INFO
        if config:
            facets |= Facet.SLIDER | Facet.RIBBON | Facet.PATCH
        return facets

    # ── The backstop ─────────────────────────────────────────────────────

    def check_deadline(self, now: float) -> Expiry | None:
        """Has the wait run out of patience? A transition, not a state.

        ANYTHING THAT WAITS ON THE INSTRUMENT NEEDS A WALL-CLOCK BACKSTOP. The
        reading indicator is only ever put out by a dump, so a device that goes
        quiet mid-load would leave the panel claiming to be reading for the rest
        of the session. It is a BACKSTOP, not a timeout: nobody should ever see
        it fire.

        A FOREGROUND WAIT ASKS ONCE MORE BEFORE GIVING UP. Everything that gets
        here means the answer did not arrive, and a dump is the only thing that
        can correct the surface, so it is worth asking for one — once, and the
        deadline is reset for it (midi_link.py:290-308).

        A BACKGROUND WAIT DOES NOT RETRY. The idle poll's own ten-second period
        IS its retry, and a second mechanism doing the same thing on an
        eight-second clock is two schedules for one job.

        Where v1 differs, deliberately: v1 gives up AT ONCE if its re-ask is
        refused, and this cannot — it is pure, so it does not know whether the
        engine's request was accepted. v1 contradicts itself on that point
        anyway: `_expire_sync` reads a refusal as "nothing is coming", while
        `resync`'s own 15-line comment says a refusal is NOT always that and
        names the collecting case, which is the common one. This resolves it in
        favour of `resync`: a refusal because a dump is already arriving is a
        reason to wait, and the one refusal that really does mean nothing is
        coming — no device — reaches `device_lost()`, which clears the wait
        immediately.

        The mode is not consulted. `sync-backstop` is a NORMAL-only task, so the
        scheduler does not call this during a scan, and a deadline that comes
        due in the wrong mode is HELD rather than dropped — which is the right
        answer for a backstop and the reason not to write the rule twice.
        """
        wait = self._wait
        if wait is None or now < wait.deadline:
            return None

        deadline, phase, foreground = wait.deadline, wait.phase, wait.foreground

        if foreground and not wait.retried:
            wait.retried = True
            wait.deadline = now + SYNC_PATIENCE_S
            return Expiry(
                action=ExpiryAction.RETRY, phase=phase, deadline=deadline,
                foreground=True,
                reason="no dump in %.0fs%s — asking the device again"
                       % (SYNC_PATIENCE_S, _about(wait)))

        self._wait = None
        if foreground:
            reason = ("no dump in %.0fs%s — the device has gone quiet; the panel "
                      "may be showing stale values" % (SYNC_PATIENCE_S, _about(wait)))
        else:
            reason = ("no answer to the idle poll in %.0fs — giving up; nothing "
                      "was waiting on it" % SYNC_PATIENCE_S)
        return Expiry(action=ExpiryAction.GIVE_UP, phase=phase, deadline=deadline,
                      foreground=foreground, reason=reason)

    # ── Internals ────────────────────────────────────────────────────────

    @staticmethod
    def _instruction(dump: Dump, wait: Wait | None, ends_wait: bool,
                     substantive: bool) -> RecordInstruction | None:
        """What the store should be told about this dump, if anything.

        ONLY A SUBSTANTIVE DUMP IS A STATEMENT ABOUT A PRESET. An announcement
        carries a name and nothing else, and §5.2 gives `RECALL_ANSWER`
        OVERWRITE authority — so filing one would blank the six macro labels,
        the author and the tags in the database. That is the "a dump is partial"
        trap one layer down, where it survives a restart. v1 is safe from it
        only because its `observe()` enriches unconditionally and has no
        overwrite path at all; nothing is lost by waiting for the config, which
        lands ~1.4 s later and says everything the announcement did.

        THE SOURCE IS ABOUT AUTHORITY, and only a dump answering OUR OWN RECALL
        is the device's fresh and complete account of a KNOWN preset. A resync
        answer, an idle poll's answer, an unsolicited front-panel dump and a
        substantive dump naming somebody other than the preset we recalled are
        all statements about whatever happens to be loaded — enriching, never
        overwriting, and never carrying an address they cannot vouch for.
        """
        if not substantive or not (dump.preset_name or "").strip():
            return None
        if ends_wait and wait is not None and wait.phase in RECALLING:
            return RecordInstruction(source=Source.RECALL_ANSWER, slot=wait.slot,
                                     clean=wait.clean)
        return RecordInstruction(source=Source.FRONT_PANEL)

    def _discard(self, verdict: Verdict, dump: Dump, wait: Wait | None,
                 now: float, substantive: bool, told_text: bool,
                 told_matrix: bool, outcome: str) -> Decision:
        return Decision(verdict=verdict, facets=Facet.NONE, ends_wait=False,
                        record=None,
                        reason=self._line(dump, wait, now, substantive,
                                          told_text, told_matrix, outcome))

    @staticmethod
    def _outcome(dump: Dump, wait: Wait | None, answered: bool,
                 substantive: bool, ends_wait: bool) -> str:
        if ends_wait:
            return "applied; the wait is over"
        if wait is None:
            return "applied"
        if not answered:
            # THE DEVICE WINS. If somebody turned the encoder on the instrument
            # while our recall was in flight, what is loaded now is what the
            # device says is loaded, and refusing to show it would be a panel
            # insisting on a preset that is not playing. But the WAIT is not
            # over, because what we asked for has not arrived
            # (midi_link.py:331).
            return ("applied, but it names %r where we expect %r — still waiting"
                    % (dump.preset_name, wait.predicted_name))
        if not substantive:
            return "applied, still waiting for the config behind it"
        return "applied, still waiting"

    @staticmethod
    def _line(dump: Dump, wait: Wait | None, now: float, substantive: bool,
              told_text: bool, told_matrix: bool, outcome: str) -> str:
        """The one line that answers "why did the panel do that".

        Everything about this path is a decision taken from `streams_seen` and
        from two integers, and none of it is visible from outside: a dump either
        changed the surface or did not, and v1's log said "synced" either way
        until this line was written. The elapsed time is here rather than left
        to be read off two timestamps because every complaint about this path is
        really about elapsed time.
        """
        at = "" if wait is None else " at +%.2fs" % (now - wait.sent_at)
        detail = ""
        if substantive:
            detail = " [%s]" % " ".join(
                what for what, told in (("text", told_text),
                                        ("matrix", told_matrix)) if told)
        return ("dump: %d messages, streams %s, preset %r%s — %s, %s%s; %s"
                % (dump.message_count, sorted(dump.streams_seen),
                   dump.preset_name, at, _provenance(wait),
                   "substantive" if substantive
                   else "ANNOUNCEMENT ONLY (no text, no matrix)",
                   detail, outcome))


def _provenance(wait: Wait | None) -> str:
    if wait is None:
        return "unsolicited"
    if wait.phase in RECALLING:
        where = "" if wait.slot is None else " of bank %d program %d" % wait.slot
        return "expected by the recall%s" % where
    if wait.phase is Phase.RESYNC_SENT:
        return "expected by the resync"
    return "expected by the idle poll (background)"


def _about(wait: Wait) -> str:
    """" after the recall of bank 30 program 7", when there is one."""
    if wait.slot is None:
        return ""
    return " after the recall of bank %d program %d" % wait.slot
