################################################################################
# test_conversation.py — the transition table, enumerated, and the bugs it ends.
#
# Two halves, and they are not the same kind of test.
#
# The first half walks §4.3's table: every (phase, stimulus) pair, asserting the
# WHOLE `Decision` — verdict, facets, ends_wait, record, and that the reason
# says why. A decision is five things and a test that checks one of them passes
# while the other four rot, which is how v1 came to have a `_wanted` that could
# be spent by an announcement with every test still green.
#
# The second half is the named bugs. Each one cost real time to find and each is
# named here for the failure rather than for the state pair, so that a future
# change that reintroduces one fails a test whose name says what has just been
# broken: the announcement spending the exemption, the thirteen-second lag, the
# idle poll landing inside a recall, the double tap, a reading mark that is
# never cleared, and a genuinely empty matrix that must still clear the badge.
#
# NOTHING HERE SLEEPS AND NOTHING READS A CLOCK. `now` is a float this file
# advances by hand, which is the whole reason the conversation takes it as an
# argument: an eight-second backstop is tested in microseconds.
################################################################################

import pytest

from osmose.core.conversation import (
    FOREGROUND,
    Conversation,
    Decision,
    ExpiryAction,
    Facet,
    Phase,
    Verdict,
)
from osmose.core.modes import Mode
from osmose.core.observations import RecordInstruction
from osmose.core.timing import STORM_WINDOW_S, SYNC_PATIENCE_S
from osmose.store.presets import Source
from osmose.wire.collector import CaptureInfo
from osmose.wire.dump import Cell, Dump
from osmose.wire.haken import Stream

SLOT = (30, 7)
LOADED = "alenvers"
OTHER = "fat model d"

#: What a config dump is entitled to overwrite: everything.
EVERYTHING = (Facet.NAME | Facet.VALUES | Facet.LABELS | Facet.INFO
              | Facet.SLIDER | Facet.RIBBON | Facet.PATCH)
#: ...and an announcement: the name it carries, and the values it did not wipe
#: because `apply` merges.
ANNOUNCED = Facet.NAME | Facet.VALUES


# ── The two transmissions a preset change makes ───────────────────────────────

def announcement(name=LOADED, count=28):
    """The ~20-message burst that says which preset is coming.

    IT CARRIES `s_ConText`, and this fixture said it did not for the whole of
    Stage A — "twenty messages cannot hold a ConText" — which is the belief that
    let the announcement eat the config on the real panel for sixty-two seconds.

    Measured on the instrument, and kept by the generated
    `tests/fixtures/corpus/recall-double-burst.json`: ~30 messages, streams
    [0, 1], a control text that is the `C=` line alone. The tags, and neither
    the six macro labels nor the author. A TRUNCATED one, which is
    worse than none — it passes every guard written as "did it tell us the
    text?" while holding almost nothing.

    What it does not carry is `s_Mat_Poke`, and that is what tells it from the
    configuration. `test_corpus_conversation.py` drives the same question
    straight from the capture, which is the only reason this fixture is right
    now: a constructed dump can only ever be as true as the belief that built
    it.
    """
    return Dump(preset_name=name,
                streams_seen={int(Stream.NAME), int(Stream.CON_TEXT)},
                message_count=count)


def config(name=LOADED, count=620, text=True, matrix=True, cells=None):
    """The ~650-message burst that says what the preset actually is."""
    streams = {int(Stream.NAME)}
    if text:
        streams.add(int(Stream.CON_TEXT))
    if matrix:
        streams.add(int(Stream.MAT_POKE))
    return Dump(preset_name=name, streams_seen=streams, message_count=count,
                cells=dict(cells or {}))


def capture(id, solicited=False, at=0.0):
    return CaptureInfo(id=id, opened_at=at, solicited=solicited)


# ── Assertions ────────────────────────────────────────────────────────────────

def check(decision: Decision, *, verdict, facets, ends_wait, record, says):
    """Assert the WHOLE decision, including the sentence a user would read."""
    assert decision.verdict is verdict
    assert decision.facets == facets, decision.facets
    assert decision.ends_wait is ends_wait
    assert decision.record == record
    assert decision.reason, "every decision must say why"
    for phrase in ([says] if isinstance(says, str) else says):
        assert phrase in decision.reason, decision.reason


def put_into(conv: Conversation, phase: Phase, now=100.0, horizon=0) -> None:
    """Drive the machine into one phase by the only routes that reach it."""
    if phase is Phase.RECALL_SENT:
        conv.recall_sent(SLOT, LOADED, horizon, now)
    elif phase is Phase.RECALL_ANNOUNCED:
        conv.recall_sent(SLOT, LOADED, horizon, now)
        conv.admit(announcement(), capture(horizon + 1), now + 0.2)
    elif phase is Phase.RESYNC_SENT:
        conv.resync_sent(True, horizon, now)
    elif phase is Phase.POLL_SENT:
        conv.resync_sent(False, horizon, now)
    assert conv.phase is phase


ALL_PHASES = list(Phase)
WAITS = [p for p in Phase if p is not Phase.IDLE]


################################################################################
# The table: questions going out
################################################################################

def test_a_fresh_conversation_is_waiting_for_nothing():
    conv = Conversation()
    assert conv.phase is Phase.IDLE
    assert conv.wait is None
    assert conv.reading is False
    assert conv.mode is Mode.NORMAL
    assert conv.check_deadline(1e9) is None, "nothing outstanding cannot expire"


def test_a_recall_arms_a_clean_foreground_wait():
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=4, now=100.0)

    assert conv.phase is Phase.RECALL_SENT
    assert conv.reading is True
    wait = conv.wait
    assert (wait.slot, wait.predicted_name, wait.horizon) == (SLOT, LOADED, 4)
    assert wait.deadline == pytest.approx(100.0 + SYNC_PATIENCE_S)
    assert wait.sent_at == 100.0
    assert wait.retried is False
    assert wait.clean is True, "nothing has been touched since the recall"


def test_a_foreground_resync_arms_a_wait_with_nothing_to_compare_against():
    """A resync asks about whatever is loaded, so there is no name to check the
    answer against and no address to file it under."""
    conv = Conversation()
    conv.resync_sent(foreground=True, horizon=2, now=100.0)

    assert conv.phase is Phase.RESYNC_SENT
    assert conv.reading is True
    assert conv.wait.slot is None
    assert conv.wait.predicted_name == ""
    assert conv.wait.clean is False, "only a recall can predict how a preset loads"


def test_the_idle_poll_arms_a_wait_that_never_lights_the_indicator():
    conv = Conversation()
    conv.resync_sent(foreground=False, horizon=2, now=100.0)

    assert conv.phase is Phase.POLL_SENT
    assert conv.reading is False, "a poll is something the user did not ask for"
    assert conv.wait.clean is False
    assert conv.wait.deadline == pytest.approx(100.0 + SYNC_PATIENCE_S), \
        "a solicited capture the device never answers wedges the collector, so " \
        "even a background ask needs a backstop"


@pytest.mark.parametrize("phase", ALL_PHASES)
def test_a_recall_may_be_sent_from_any_phase_and_the_horizon_rises(phase):
    """Changing your mind must stay possible. The horizon rising is what makes
    the first recall's answer a leftover, so the double tap is not a case."""
    conv = Conversation()
    put_into(conv, phase, now=100.0, horizon=3)

    conv.recall_sent((31, 2), OTHER, horizon=9, now=101.0)

    assert conv.phase is Phase.RECALL_SENT
    assert conv.wait.horizon == 9
    assert conv.wait.slot == (31, 2)
    assert conv.wait.predicted_name == OTHER
    assert conv.wait.clean is True


@pytest.mark.parametrize("phase", ALL_PHASES)
def test_a_foreground_resync_replaces_whatever_was_outstanding(phase):
    conv = Conversation()
    put_into(conv, phase, now=100.0, horizon=3)

    conv.resync_sent(foreground=True, horizon=9, now=101.0)

    assert conv.phase is Phase.RESYNC_SENT
    assert conv.wait.horizon == 9
    assert conv.wait.predicted_name == ""


@pytest.mark.parametrize("phase", WAITS)
def test_a_background_poll_never_displaces_a_wait(phase, caplog):
    """Its own predicate requires `phase is IDLE`, so this cannot happen from
    the engine — and if it ever does, the wait somebody is watching wins, and
    the machine says so rather than swallowing it."""
    conv = Conversation()
    put_into(conv, phase, now=100.0, horizon=3)

    conv.resync_sent(foreground=False, horizon=9, now=101.0)

    assert conv.phase is phase
    assert conv.wait.horizon == 3
    assert "idle poll" in caplog.text


################################################################################
# The table: admitting a dump against a recall
################################################################################

def test_the_announcement_carries_the_name_and_the_wait_continues():
    """RECALL_SENT --announcement--> RECALL_ANNOUNCED.

    It carries the name, so the name may be applied; it carries nothing else,
    so the reading indicator must stay lit across the gap.
    """
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    check(conv.admit(announcement(), capture(1), 100.21),
          verdict=Verdict.APPLY, facets=ANNOUNCED, ends_wait=False, record=None,
          says=["ANNOUNCEMENT ONLY", "still waiting", "at +0.21s"])

    assert conv.phase is Phase.RECALL_ANNOUNCED
    assert conv.reading is True


def test_an_announcement_answers_a_slot_the_database_has_never_seen():
    """No prediction means any dump answers — which is what this did before
    there was anything to compare against."""
    conv = Conversation()
    conv.recall_sent(SLOT, "", horizon=0, now=100.0)

    check(conv.admit(announcement(OTHER), capture(1), 100.2),
          verdict=Verdict.APPLY, facets=ANNOUNCED, ends_wait=False, record=None,
          says="ANNOUNCEMENT ONLY")

    assert conv.phase is Phase.RECALL_ANNOUNCED


@pytest.mark.parametrize("phase", [Phase.RECALL_SENT, Phase.RECALL_ANNOUNCED])
def test_the_config_ends_the_recall_and_is_filed_against_the_slot(phase):
    conv = Conversation()
    put_into(conv, phase, now=100.0)

    check(conv.admit(config(), capture(2), 101.42),
          verdict=Verdict.APPLY, facets=EVERYTHING, ends_wait=True,
          record=RecordInstruction(source=Source.RECALL_ANSWER, slot=SLOT,
                                   clean=True),
          says=["substantive", "[text matrix]", "the wait is over"])

    assert conv.phase is Phase.IDLE
    assert conv.reading is False


def test_a_dump_already_in_flight_when_the_recall_went_out_is_a_leftover():
    """The one staleness signal that is CERTAIN, and in v2 it is arithmetic:
    `capture.id <= horizon` means the collection was open when the question was
    asked, so it describes the preset we have just LEFT."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=7, now=100.0)

    check(conv.admit(config(OTHER), capture(7), 100.4),
          verdict=Verdict.DISCARD_LEFTOVER, facets=Facet.NONE, ends_wait=False,
          record=None,
          says=["already being collected", "just left", "horizon 7"])

    assert conv.phase is Phase.RECALL_SENT, "the wait is untouched"
    assert conv.reading is True


def test_a_leftover_that_names_the_expected_preset_is_still_the_answer():
    """The rescue for a collector that swallowed the announcement behind the
    leftover: a dump naming the preset we asked for IS the answer, whatever
    provoked it."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=7, now=100.0)

    check(conv.admit(config(LOADED), capture(7), 100.4),
          verdict=Verdict.APPLY, facets=EVERYTHING, ends_wait=True,
          record=RecordInstruction(source=Source.RECALL_ANSWER, slot=SLOT,
                                   clean=True),
          says="the wait is over")

    assert conv.phase is Phase.IDLE


def test_a_predicted_name_may_never_discard_a_dump():
    """Certain provenance may discard; a prediction may only end or extend a
    wait. A dump naming somebody else, with a horizon that clears it, is
    applied."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    decision = conv.admit(config(OTHER), capture(1), 100.4)
    assert decision.verdict is Verdict.APPLY


@pytest.mark.parametrize("phase", [Phase.RECALL_SENT, Phase.RECALL_ANNOUNCED])
def test_a_substantive_dump_naming_someone_else_is_applied_but_does_not_end_it(phase):
    """THE DEVICE WINS. If somebody turned the encoder on the instrument while
    our recall was in flight, what is loaded now is what the device says is
    loaded — but the wait is not over, because what we asked for has not
    arrived. It is filed as a front-panel change, with no address: it is not the
    preset that lives in the slot we recalled."""
    conv = Conversation()
    put_into(conv, phase, now=100.0)

    check(conv.admit(config(OTHER), capture(2), 101.0),
          verdict=Verdict.APPLY, facets=EVERYTHING, ends_wait=False,
          record=RecordInstruction(source=Source.FRONT_PANEL, slot=None,
                                   clean=False),
          says=["still waiting", repr(OTHER), repr(LOADED)])

    assert conv.phase is phase, "the phase does not move for somebody else's dump"
    assert conv.reading is True


def test_an_announcement_naming_someone_else_does_not_advance_the_phase():
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    check(conv.admit(announcement(OTHER), capture(1), 100.2),
          verdict=Verdict.APPLY, facets=ANNOUNCED, ends_wait=False, record=None,
          says="still waiting")

    assert conv.phase is Phase.RECALL_SENT, \
        "our recall has not been announced yet"


def test_a_second_announcement_leaves_the_phase_where_it_is():
    conv = Conversation()
    put_into(conv, Phase.RECALL_ANNOUNCED, now=100.0)

    check(conv.admit(announcement(), capture(2), 100.6),
          verdict=Verdict.APPLY, facets=ANNOUNCED, ends_wait=False, record=None,
          says="ANNOUNCEMENT ONLY")

    assert conv.phase is Phase.RECALL_ANNOUNCED


################################################################################
# The table: admitting a dump against a resync and against the poll
################################################################################

def test_a_resync_is_answered_by_any_substantive_dump():
    """No prediction, so any name answers — and no address, so what it teaches
    the store is a front-panel observation rather than a slot's own account."""
    conv = Conversation()
    conv.resync_sent(foreground=True, horizon=1, now=100.0)

    check(conv.admit(config(OTHER), capture(2), 101.4),
          verdict=Verdict.APPLY, facets=EVERYTHING, ends_wait=True,
          record=RecordInstruction(source=Source.FRONT_PANEL, slot=None,
                                   clean=False),
          says=["expected by the resync", "the wait is over"])

    assert conv.phase is Phase.IDLE
    assert conv.reading is False


def test_an_announcement_does_not_end_a_resync():
    conv = Conversation()
    conv.resync_sent(foreground=True, horizon=1, now=100.0)

    check(conv.admit(announcement(), capture(2), 100.2),
          verdict=Verdict.APPLY, facets=ANNOUNCED, ends_wait=False, record=None,
          says="ANNOUNCEMENT ONLY")

    assert conv.phase is Phase.RESYNC_SENT, "there is no RESYNC_ANNOUNCED"
    assert conv.reading is True


def test_a_poll_answer_is_applied_without_the_indicator_ever_lighting():
    conv = Conversation()
    lit = [conv.reading]
    conv.resync_sent(foreground=False, horizon=1, now=100.0)
    lit.append(conv.reading)

    check(conv.admit(config(), capture(2), 101.4),
          verdict=Verdict.APPLY, facets=EVERYTHING, ends_wait=True,
          record=RecordInstruction(source=Source.FRONT_PANEL, slot=None,
                                   clean=False),
          says="background")

    lit.append(conv.reading)
    assert lit == [False, False, False], \
        "the indicator means 'this is not current yet'; a poll must never touch it"
    assert conv.phase is Phase.IDLE


def test_a_poll_answer_is_never_kept_as_the_preset_loads():
    """Otherwise the idle poll files somebody's half-hour-old tweak as the
    preset's own state, the next recall paints that, and the device contradicts
    it 1.4 s later."""
    conv = Conversation()
    conv.resync_sent(foreground=False, horizon=1, now=100.0)
    decision = conv.admit(config(), capture(2), 101.4)
    assert decision.record.clean is False


def test_a_poll_answer_has_no_exemption_from_the_storm_limiter():
    """Nobody is watching for it, so it queues behind the rate limit like any
    other dump the device volunteered."""
    conv = Conversation()
    conv.admit(config(), capture(1), 100.0)            # arms the limiter
    conv.resync_sent(foreground=False, horizon=1, now=100.5)

    check(conv.admit(config(), capture(2), 101.0),
          verdict=Verdict.DISCARD_STORM, facets=Facet.NONE, ends_wait=False,
          record=None, says=["minimum is", "1.00s since"])

    assert conv.phase is Phase.POLL_SENT, "the wait is untouched by a discard"


################################################################################
# The table: admitting a dump with nothing outstanding
################################################################################

def test_an_unsolicited_config_is_applied_and_filed_as_a_front_panel_change():
    conv = Conversation()

    check(conv.admit(config(OTHER), capture(1), 100.0),
          verdict=Verdict.APPLY, facets=EVERYTHING, ends_wait=False,
          record=RecordInstruction(source=Source.FRONT_PANEL, slot=None,
                                   clean=False),
          says=["unsolicited", "substantive"])

    assert conv.phase is Phase.IDLE


def test_an_unsolicited_announcement_teaches_the_store_nothing():
    """ONLY A SUBSTANTIVE DUMP IS A STATEMENT ABOUT A PRESET. An announcement
    carries a name and nothing else, and filing one under a source with
    overwrite authority would blank the macro labels, the author and the tags in
    the database — the 'a dump is partial' trap one layer down, where it
    survives a restart."""
    conv = Conversation()

    check(conv.admit(announcement(OTHER), capture(1), 100.0),
          verdict=Verdict.APPLY, facets=ANNOUNCED, ends_wait=False, record=None,
          says="ANNOUNCEMENT ONLY")


def test_nothing_can_be_a_leftover_when_nothing_was_asked():
    conv = Conversation()
    decision = conv.admit(config(), capture(1), 100.0)
    assert decision.verdict is Verdict.APPLY


################################################################################
# The table: a scan owns the instrument
################################################################################

@pytest.mark.parametrize("dump", [announcement(), config(), config(OTHER)])
def test_every_dump_is_discarded_while_a_scan_owns_the_instrument(dump):
    """Every one of a scan's 640 recalls makes the device volunteer a dump
    nobody asked for. Applying those repainted the surface 640 times and armed
    the rate limiter against the dumps the scanner WAS waiting for."""
    conv = Conversation()
    conv.scan_started()

    check(conv.admit(dump, capture(1), 100.0),
          verdict=Verdict.DISCARD_SCAN, facets=Facet.NONE, ends_wait=False,
          record=None, says="a scan owns the instrument")


def test_a_scan_discard_does_not_arm_the_storm_limiter():
    conv = Conversation()
    conv.scan_started()
    conv.admit(config(), capture(1), 100.0)
    assert conv.last_applied_at == float("-inf")


def test_a_scan_takes_the_outstanding_wait_with_it():
    """Every dump is now DISCARD_SCAN, so a wait that survived into a scan is a
    wait nothing can answer — it would hold the reading indicator lit for the
    twenty minutes the panel spends showing scan progress."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    conv.scan_started()

    assert conv.mode is Mode.SCANNING
    assert conv.phase is Phase.IDLE
    assert conv.reading is False


def test_the_mode_returns_to_normal_when_the_scanner_reports_finished():
    conv = Conversation()
    conv.scan_started()
    conv.scan_finished()
    assert conv.mode is Mode.NORMAL
    assert conv.admit(config(), capture(1), 100.0).verdict is Verdict.APPLY


def test_a_lost_device_ends_the_wait_and_leaves_the_mode_alone():
    """Mode is set in exactly one place and cleared in exactly one; a cable
    pulled mid-scan ends the scan through the scanner, not through here."""
    conv = Conversation()
    conv.scan_started()
    conv.scan_finished()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    conv.device_lost()

    assert conv.phase is Phase.IDLE
    assert conv.reading is False
    assert conv.mode is Mode.NORMAL

    conv.scan_started()
    conv.device_lost()
    assert conv.mode is Mode.SCANNING


################################################################################
# Facet derivation — "a dump is a PARTIAL statement", in one function
################################################################################

def test_values_are_taken_from_every_dump():
    """`apply` merges and `values_from_dump` only reports what it saw, so there
    is nothing to guard against."""
    for dump in (announcement(), config(), config(text=False),
                 config(matrix=False), Dump(message_count=3)):
        assert Facet.VALUES in Conversation.facets_for(dump)


def test_the_labels_and_the_credit_need_the_text_stream():
    assert Facet.LABELS not in Conversation.facets_for(config(text=False))
    assert Facet.INFO not in Conversation.facets_for(config(text=False))
    assert Facet.LABELS in Conversation.facets_for(config(text=True))
    assert Facet.INFO in Conversation.facets_for(config(text=True))


def test_the_slider_link_needs_the_matrix_stream():
    assert Facet.SLIDER not in Conversation.facets_for(config(matrix=False))
    assert Facet.SLIDER in Conversation.facets_for(config(matrix=True))


def test_a_dump_that_names_nothing_may_not_overwrite_the_name():
    assert Facet.NAME not in Conversation.facets_for(config(name=""))
    assert Facet.NAME not in Conversation.facets_for(config(name="   "))
    assert Facet.NAME in Conversation.facets_for(config(name=LOADED))


def test_matrix_pokes_alone_are_substantive():
    """MAT_POKE alone is enough, and a matrix poke is not values."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    decision = conv.admit(config(text=False), capture(1), 101.0)
    assert decision.ends_wait is True
    assert Facet.RIBBON in decision.facets
    assert "[matrix]" in decision.reason


def test_control_text_alone_is_AN_ANNOUNCEMENT_not_the_configuration():
    """The reversal, and the reason is on the wire rather than in an argument.

    This asserted the opposite until 2026-08-01, and the code agreed with it:
    a dump carrying `s_ConText` and no `s_Mat_Poke` was `substantive`. That is
    the shape of an ANNOUNCEMENT — which therefore ended the wait, armed the
    storm limiter against the config behind it, wiped the macro labels and was
    filed as the preset's state.

    The configuration is the thing that carries `s_Mat_Poke`. See `admit`.
    """
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    decision = conv.admit(config(matrix=False), capture(1), 101.0)
    assert decision.ends_wait is False, \
        "the reading indicator went out while nothing on screen was current"
    assert Facet.LABELS not in decision.facets
    assert Facet.RIBBON not in decision.facets


def test_the_announcement_may_not_touch_the_badge():
    facets = Conversation.facets_for(announcement())
    assert Facet.RIBBON not in facets
    assert Facet.PATCH not in facets


################################################################################
# The backstop
################################################################################

def test_a_wait_that_is_not_due_reports_nothing():
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    assert conv.check_deadline(100.0 + SYNC_PATIENCE_S - 0.01) is None


def test_the_first_expiry_of_a_foreground_wait_asks_the_device_again():
    """A dump is the only thing that can correct the surface, so it is worth
    asking for one — once."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    expiry = conv.check_deadline(108.5)

    assert expiry.action is ExpiryAction.RETRY
    assert expiry.phase is Phase.RECALL_SENT
    assert expiry.deadline == pytest.approx(100.0 + SYNC_PATIENCE_S)
    assert expiry.foreground is True
    assert "asking the device again" in expiry.reason
    assert "bank 30 program 7" in expiry.reason
    assert conv.phase is Phase.RECALL_SENT, "the wait continues"
    assert conv.reading is True
    assert conv.wait.retried is True
    assert conv.wait.deadline == pytest.approx(108.5 + SYNC_PATIENCE_S)


def test_the_second_expiry_gives_up_and_returns_to_idle():
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    conv.check_deadline(108.5)

    expiry = conv.check_deadline(117.0)

    assert expiry.action is ExpiryAction.GIVE_UP
    assert expiry.foreground is True
    assert "gone quiet" in expiry.reason
    assert conv.phase is Phase.IDLE
    assert conv.reading is False


def test_expiry_is_a_transition_and_not_a_resting_state():
    """A resting 'expired' state is a state that can be entered and then not
    left, which is precisely the failure the backstop exists to prevent."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    conv.check_deadline(108.5)
    conv.check_deadline(117.0)

    assert conv.check_deadline(1e9) is None
    assert conv.phase is Phase.IDLE


def test_a_background_wait_gives_up_at_once_rather_than_retrying():
    """The idle poll's own ten-second period IS its retry. Two mechanisms for
    one job, one of them on an eight-second clock, is a schedule nobody can
    reason about."""
    conv = Conversation()
    conv.resync_sent(foreground=False, horizon=0, now=100.0)

    expiry = conv.check_deadline(108.5)

    assert expiry.action is ExpiryAction.GIVE_UP
    assert expiry.foreground is False
    assert "nothing was waiting on it" in expiry.reason
    assert conv.phase is Phase.IDLE, \
        "a poll that stayed outstanding would block every future poll"


def test_a_fresh_wait_gets_a_fresh_second_chance():
    """`retried` belongs to the wait it was granted for."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    conv.check_deadline(108.5)
    assert conv.wait.retried is True

    conv.recall_sent(SLOT, LOADED, horizon=1, now=109.0)
    assert conv.wait.retried is False
    assert conv.check_deadline(117.5).action is ExpiryAction.RETRY


def test_a_resync_expiring_names_no_slot():
    conv = Conversation()
    conv.resync_sent(foreground=True, horizon=0, now=100.0)
    expiry = conv.check_deadline(108.5)
    assert expiry.action is ExpiryAction.RETRY
    assert "bank" not in expiry.reason


################################################################################
# The storm limiter
################################################################################

def test_the_limiter_holds_back_what_the_device_volunteers_too_fast():
    """One device got stuck announcing itself and delivered 34 complete config
    dumps in 30 seconds. Applying one ends in a full value reset, which
    re-animates every control, so the panel flickered continuously and was
    reported as a hardware fault."""
    conv = Conversation()
    assert conv.admit(config(), capture(1), 100.0).verdict is Verdict.APPLY

    check(conv.admit(config(), capture(2), 100.5),
          verdict=Verdict.DISCARD_STORM, facets=Facet.NONE, ends_wait=False,
          record=None, says="minimum is")

    assert conv.dropped == 1
    assert conv.admit(config(), capture(3),
                      100.0 + STORM_WINDOW_S).verdict is Verdict.APPLY


def test_a_foreground_wait_exempts_its_answer_from_the_limiter():
    """The rate limit is about what the device volunteers, not about what the
    user is waiting to see."""
    conv = Conversation()
    conv.admit(config(), capture(1), 100.0)                 # arms the limiter
    conv.recall_sent(SLOT, LOADED, horizon=1, now=100.2)

    decision = conv.admit(config(), capture(2), 100.9)      # well inside 2s
    assert decision.verdict is Verdict.APPLY
    assert decision.ends_wait is True


def test_the_exemption_is_spent_by_the_transition_to_idle():
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    conv.admit(config(), capture(1), 100.9)                 # ends the wait
    assert conv.phase is Phase.IDLE

    check(conv.admit(config(), capture(2), 101.2),
          verdict=Verdict.DISCARD_STORM, facets=Facet.NONE, ends_wait=False,
          record=None, says="minimum is")


def test_a_dump_the_limiter_turned_away_does_not_move_its_clock():
    """Otherwise a storming device would push the window ahead of itself for
    ever and nothing would ever be applied again."""
    conv = Conversation()
    conv.admit(config(), capture(1), 100.0)
    conv.admit(config(), capture(2), 101.0)                 # dropped
    assert conv.last_applied_at == 100.0


def test_a_leftover_does_not_arm_the_limiter():
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=7, now=100.0)
    conv.admit(config(OTHER), capture(7), 100.4)
    assert conv.last_applied_at == float("-inf")


def test_the_dropped_count_is_taken_and_reset():
    """For the `storm-report` task, which says it out loud every ten seconds
    rather than once per dump."""
    conv = Conversation()
    conv.admit(config(), capture(1), 100.0)
    conv.admit(config(), capture(2), 100.4)
    conv.admit(config(), capture(3), 100.8)

    assert conv.take_dropped() == 2
    assert conv.take_dropped() == 0


################################################################################
# What a touch does
################################################################################

def test_touching_a_control_stops_the_dump_being_kept_as_the_preset():
    """A cached snapshot has to mean 'what you get when you recall this', or
    recalling it would restore somebody's half-hour-old tweak and the dump would
    contradict it 1.4 s later."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)

    conv.note_user_send()

    assert conv.wait.clean is False
    decision = conv.admit(config(), capture(1), 101.4)
    assert decision.record == RecordInstruction(source=Source.RECALL_ANSWER,
                                                slot=SLOT, clean=False)


def test_a_touch_with_nothing_outstanding_is_harmless():
    conv = Conversation()
    conv.note_user_send()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    assert conv.wait.clean is True, "the touch belonged to the preset before"


################################################################################
# `clean_since_identity` — `wiring.py`'s RESET baseline, generalised past the
# one recall `Wait.clean` is scoped to (TODO.md's "OPEN BUG — RESET can go
# dark with changed cells still on screen").
################################################################################

def test_an_identity_change_starts_clean_with_no_wait_at_all():
    """A front-panel preset change creates no `Wait` — the device volunteers
    the dump, nobody asked — so `Wait.clean` cannot answer "has anything been
    touched since the preset changed". This is the fact `wiring.py` needs
    instead, and it holds with no `Wait` in the picture at all."""
    conv = Conversation()
    conv.identity_changed()
    assert conv.wait is None, "an identity change alone asks nothing"
    assert conv.clean_since_identity is True


def test_a_touch_after_the_identity_change_taints_it_with_no_wait_either():
    conv = Conversation()
    conv.identity_changed()
    conv.note_user_send()
    assert conv.clean_since_identity is False


def test_a_recalls_own_touch_taints_both_flags_at_once():
    """One call already reaches both — `note_user_send` is the SAME touch a
    matrix edit and a knob both already call, so there is nowhere for the
    two flags to fall out of step."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    conv.identity_changed()
    conv.note_user_send()
    assert conv.wait.clean is False
    assert conv.clean_since_identity is False


def test_the_next_identity_change_resets_it_regardless_of_the_old_taint():
    conv = Conversation()
    conv.identity_changed()
    conv.note_user_send()
    assert conv.clean_since_identity is False

    conv.identity_changed()
    assert conv.clean_since_identity is True, (
        "a NEW preset's own state has nothing to do with what was touched "
        "in the one before it")


################################################################################
# Every decision says why
################################################################################

def test_every_verdict_in_the_table_produces_a_sentence():
    """`reason` is a field rather than something the caller composes because the
    debug line is the single most useful diagnostic in the project, and its
    content is entirely determined by the decision."""
    seen = {}
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=1, now=100.0)
    seen[Verdict.DISCARD_LEFTOVER] = conv.admit(config(OTHER), capture(1), 100.2)
    seen[Verdict.APPLY] = conv.admit(config(), capture(2), 101.4)
    seen[Verdict.DISCARD_STORM] = conv.admit(config(), capture(3), 101.9)
    conv.scan_started()
    seen[Verdict.DISCARD_SCAN] = conv.admit(config(), capture(4), 102.5)

    assert set(seen) == set(Verdict), "every verdict must be reachable"
    for verdict, decision in seen.items():
        assert decision.verdict is verdict
        assert decision.reason.startswith("dump: 620 messages, streams ")
        assert repr(decision.reason)


################################################################################
# The named bugs. Each of these cost real time to find.
################################################################################

def test_the_announcement_does_not_spend_the_exemption():
    """v1's `_wanted` went on the FIRST dump of any kind — including the
    announcement, which is not what anybody is waiting for. Tap two presets a
    second apart and the second one's config then arrived inside the 2 s
    rate-limit window with its exemption already spent, and was dropped."""
    conv = Conversation()
    conv.admit(config(), capture(1), 100.0)                 # arms the limiter
    conv.recall_sent(SLOT, LOADED, horizon=1, now=100.2)

    conv.admit(announcement(), capture(2), 100.4)           # would have spent it
    assert conv.reading is True

    decision = conv.admit(config(), capture(3), 101.0)      # still inside 2s
    assert decision.verdict is Verdict.APPLY, \
        "the exemption belongs to the dump that ANSWERS, not to the first one"
    assert decision.ends_wait is True


def test_the_thirteen_second_bug():
    """An announcement must not ARM the rate limiter against the dump it
    precedes. It did, so the config behind it was dropped outright — dropped,
    not deferred, so the next update waited for the idle poll: thirteen
    seconds."""
    conv = Conversation()

    conv.admit(announcement(), capture(1), 100.2)
    assert conv.last_applied_at == float("-inf"), \
        "twenty messages that carry only a name have not stated anything"

    decision = conv.admit(config(), capture(2), 101.4)
    assert decision.verdict is Verdict.APPLY
    assert decision.facets == EVERYTHING


def test_the_idle_poll_that_landed_inside_a_recall():
    """The poll asks at capture n; the recall a beat later records horizon n;
    the poll's dump arrives carrying id == n and fails the comparison. In v1
    this put the old name, the old labels and the old values back over the
    database's prediction, turned the reading indicator off while the panel was
    anything but current, and armed the rate limiter against the config that did
    answer."""
    conv = Conversation()
    conv.resync_sent(foreground=False, horizon=3, now=100.0)   # opens capture 4
    conv.recall_sent(SLOT, LOADED, horizon=4, now=100.6)       # mid-poll

    stale = conv.admit(config(OTHER), capture(4), 101.2)
    assert stale.verdict is Verdict.DISCARD_LEFTOVER
    assert conv.reading is True, "the indicator must not be put out by a leftover"
    assert conv.last_applied_at == float("-inf"), "and the limiter must not arm"

    answer = conv.admit(config(LOADED), capture(5), 102.0)
    assert answer.verdict is Verdict.APPLY
    assert answer.ends_wait is True


def test_the_double_tap_needs_no_special_case():
    """Tapping a second preset before the first one's config lands re-arms the
    wait with a HIGHER horizon, so the first recall's own answer is now a
    leftover and is discarded on the same clause as everybody else's."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=1, now=100.0)
    conv.admit(announcement(LOADED), capture(2), 100.2)
    conv.recall_sent((31, 2), OTHER, horizon=2, now=100.4)

    first = conv.admit(config(LOADED), capture(2), 101.4)
    assert first.verdict is Verdict.DISCARD_LEFTOVER

    second = conv.admit(config(OTHER), capture(3), 102.0)
    assert second.verdict is Verdict.APPLY
    assert second.record == RecordInstruction(source=Source.RECALL_ANSWER,
                                              slot=(31, 2), clean=True)
    assert conv.phase is Phase.IDLE


def test_the_reading_mark_is_never_left_lit_by_a_device_that_goes_quiet():
    """The indicator is only ever put out by a dump, so a device that goes quiet
    mid-load would leave the panel claiming to be reading for the rest of the
    session. An indicator that lies once is not believed again."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    assert conv.reading is True

    assert conv.check_deadline(108.1).action is ExpiryAction.RETRY
    assert conv.reading is True, "one more ask before giving up"
    assert conv.check_deadline(116.2).action is ExpiryAction.GIVE_UP
    assert conv.reading is False


def test_a_genuinely_empty_matrix_still_clears_the_badge():
    """THE BADGE IS GUARDED ON `substantive`, NEVER ON `dump.cells`. Guarding on
    the cells reads perfectly and is wrong: a preset whose matrix is genuinely
    EMPTY would then never clear the badge, and would wear the previous preset's
    insignia for as long as it is loaded. No cells is a real answer, and it
    should be drawn as sixty-one dark stripes."""
    full = config(cells={(13, 13): Cell(13, 13, 100)})
    empty = config(name=OTHER, cells={})

    assert Facet.RIBBON in Conversation.facets_for(full)
    assert Facet.PATCH in Conversation.facets_for(full)
    assert Facet.RIBBON in Conversation.facets_for(empty), \
        "a dump that carried the config is the authority on the patch whether " \
        "or not it found anything in it"
    assert Facet.PATCH in Conversation.facets_for(empty)


def test_the_whole_of_a_preset_change_end_to_end():
    """The ordinary sequence, in one place: a recall, its announcement, its
    config, and the panel back at rest with the preset filed against its slot."""
    conv = Conversation()
    conv.recall_sent(SLOT, LOADED, horizon=0, now=100.0)
    assert (conv.phase, conv.reading) == (Phase.RECALL_SENT, True)

    announced = conv.admit(announcement(), capture(1), 100.21)
    assert (conv.phase, conv.reading) == (Phase.RECALL_ANNOUNCED, True)
    assert announced.facets == ANNOUNCED and announced.record is None

    answer = conv.admit(config(), capture(2), 101.42)
    assert (conv.phase, conv.reading) == (Phase.IDLE, False)
    assert answer.facets == EVERYTHING
    assert answer.record == RecordInstruction(source=Source.RECALL_ANSWER,
                                              slot=SLOT, clean=True)
    assert "at +1.42s" in answer.reason


def test_the_foreground_phases_are_exactly_the_ones_that_read():
    """`Bridge._syncing` was an attribute set from two places and cleared from
    three. Derived from the phase, it cannot disagree with it."""
    for phase in Phase:
        conv = Conversation()
        put_into(conv, phase)
        assert conv.reading is (phase in FOREGROUND)
