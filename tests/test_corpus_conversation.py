################################################################################
# test_corpus_conversation.py — the conversation, driven by the real instrument.
#
# Every other test of the conversation constructs its dumps. That is the right
# way to cover a transition table and it has one blind spot, which this file
# exists for: a constructed dump is built from what we BELIEVE the instrument
# sends, so a test and the code it tests can agree with each other and both be
# wrong about the wire.
#
# They were. The corpus was captured on 2026-08-01, committed, and never opened
# by a test; the code's own comment said "twenty messages cannot hold
# `s_ConText`" and burst 0 of `recall-double-burst.json` is 28 messages
# with `s_ConText` in it. The consequence ran on the panel for as long as both
# versions have existed — see `test_the_announcement_does_not_eat_the_config`.
#
# THE TIMINGS ARE THE INSTRUMENT'S. The gap between the announcement and the
# config is whatever the Osmose took, so the storm limiter is being asked the
# question it is actually asked, with the interval it is actually given.
################################################################################

import pytest

from osmose.core.conversation import Conversation, Facet, Verdict
from osmose.wire.haken import Stream
from tests import synthetic

from . import corpus


@pytest.fixture
def conversation():
    return Conversation()


################################################################################
# What the instrument actually sends
################################################################################

def test_the_corpus_is_readable_and_says_what_it_is():
    """Non-vacuity. Every assertion below is about these four files.

    It is a NAMED LIST rather than a count, and it earned that on 2026-08-02:
    four captures of somebody playing were committed into the corpus directory,
    and this assertion, the config/announcement split in `test_dump.py` and the
    "not one voice" sweep in `test_keyboard.py` all failed together. They were
    right — a performance is a different kind of evidence and the corpus had
    silently changed shape. The performances live in `fixtures/keyboard/` now.
    If this fails, ask what was added and whether it belongs, rather than
    widening the list.
    """
    assert corpus.scenarios() == [
        "front-panel-change", "poll-recall-collision",
        "recall-double-burst", "scan-segment-4-slots"]
    assert not [name for name in corpus.scenarios() if name.startswith("keyboard")]


def test_a_recall_is_two_bursts_and_the_first_is_small():
    announcement, config = corpus.substantial("recall-double-burst")
    assert len(announcement.messages) < 50
    assert len(config.messages) > 500
    assert config.at - announcement.at > 0.5, \
        "the gap between the two is what the storm limiter has to survive"


def test_THE_ANNOUNCEMENT_CARRIES_A_TRUNCATED_CONTROL_TEXT():
    """The false premise, pinned so it cannot be re-assumed.

    Both versions' comments say twenty messages cannot hold `s_ConText`. They
    hold a SHORT one — the tags and nothing else — which is worse than holding
    none: it passes every guard written as "did it tell us the text?" while
    carrying neither the six macro labels nor the author.
    """
    announcement, config = corpus.substantial("recall-double-burst")

    assert Stream.CON_TEXT in announcement.dump.streams_seen
    assert Stream.MAT_POKE not in announcement.dump.streams_seen
    assert Stream.MAT_POKE in config.dump.streams_seen

    assert announcement.dump.control_text == synthetic.preset("gamma")["tags_text"]
    assert "A=" not in announcement.dump.control_text, "no author"
    assert "i=" not in announcement.dump.control_text, "no macro labels"
    assert "A=" in config.dump.control_text and "i=" in config.dump.control_text


def test_only_the_config_carries_the_patch():
    announcement, config = corpus.substantial("recall-double-burst")
    assert not announcement.dump.cells
    assert len(config.dump.cells) > 20


################################################################################
# ...and what the conversation does with it
################################################################################

def test_the_announcement_does_not_eat_the_config(conversation):
    """THE BUG THIS FILE WAS WRITTEN FOR, and it ran on the panel.

    The storm limiter turns away an unsolicited dump arriving too soon after the
    last applied one — a guard against a device stuck in a dump loop. It is
    armed by `substantive`, and `substantive` used to mean "text OR matrix", so
    the announcement armed it and the ~700-message config behind it was DROPPED.

    On the Pi, 2026-08-01 22:09: a front-panel change to 'aplassian' announced
    at 22:09:13, its config was dropped at 22:09:14, and the panel showed the
    new name over the PREVIOUS preset's values until the idle poll fetched it
    again at 22:10:15 — sixty-two seconds later.
    """
    announcement, config = corpus.substantial("recall-double-burst")

    first = conversation.admit(announcement.dump, announcement.capture,
                               announcement.at)
    assert first.applied, "the announcement carries the name and must be applied"

    second = conversation.admit(config.dump, config.capture, config.at)
    assert second.applied, (
        f"the config was turned away: {second.verdict}. The announcement armed "
        f"the storm limiter against the dump it precedes.")
    assert second.verdict is not Verdict.DISCARD_STORM


def test_the_announcement_does_not_wipe_the_macro_names(conversation):
    """It carries the TAGS and no labels, so applying its text as though it
    were the whole statement empties all six macro names, the author and the
    mod-slider link — and puts them back a second later when the config lands.
    """
    announcement, _config = corpus.substantial("recall-double-burst")
    decision = conversation.admit(announcement.dump, announcement.capture,
                                  announcement.at)
    assert Facet.NAME in decision.facets, "the name is what it is FOR"
    assert Facet.LABELS not in decision.facets
    assert Facet.INFO not in decision.facets


def test_the_announcement_does_not_blank_the_patch_badge(conversation):
    """Twenty-eight messages carry no patch points, and a badge that emptied
    for the second between the two bursts is the same flicker the text guard
    exists to prevent."""
    announcement, config = corpus.substantial("recall-double-burst")
    first = conversation.admit(announcement.dump, announcement.capture,
                               announcement.at)
    assert Facet.RIBBON not in first.facets
    assert Facet.PATCH not in first.facets

    second = conversation.admit(config.dump, config.capture, config.at)
    assert Facet.RIBBON in second.facets
    assert Facet.PATCH in second.facets


def test_the_announcement_is_not_filed_as_the_presets_state(conversation):
    """`_remember` writing the announcement is how the library came to hold
    172-byte stubs where a real dump is 2,615 — a preset that says nothing
    about what it HOLDS, which the seed then treats as a hit."""
    announcement, config = corpus.substantial("recall-double-burst")

    first = conversation.admit(announcement.dump, announcement.capture,
                               announcement.at)
    assert first.record is None or not first.record.clean, (
        "the announcement produced a store record; that is the stub-snapshot "
        "bug, and it degrades one preset per recall")

    second = conversation.admit(config.dump, config.capture, config.at)
    assert second.record is not None


def test_the_config_ends_the_wait_and_the_announcement_does_not(conversation):
    """The reading indicator stays lit across the gap between the two bursts:
    an announcement says which preset is COMING, not what it holds."""
    announcement, config = corpus.substantial("recall-double-burst")
    conversation.recall_sent(slot=(30, 7), predicted_name=synthetic.preset("gamma")["name"],
                             horizon=0, now=0.0)

    conversation.admit(announcement.dump, announcement.capture, announcement.at)
    assert conversation.reading, "the announcement put the indicator out early"

    conversation.admit(config.dump, config.capture, config.at)
    assert not conversation.reading


def test_a_scan_segment_is_all_double_bursts_and_none_of_it_applies(conversation):
    """A scan owns the instrument: every one of its recalls makes the device
    volunteer a dump nobody asked for, and applying them repainted the surface
    640 times."""
    conversation.scan_started()
    bursts = corpus.substantial("scan-segment-4-slots")
    # NON-VACUITY, and this is the ONE test in this file that needs it stated.
    # The other nine unpack `announcement, config = …` and raise outright if
    # the corpus ever stops supplying them; this one counts, and `applied == 0`
    # is exactly what an empty list gives. MEASURED: with `substantial()`
    # stubbed to return `[]` this was the only test in the file to survive.
    assert len(bursts) == 8, (
        f"the scan segment holds {len(bursts)} substantial bursts where it "
        f"held 8 — `applied == 0` below is what NO bursts also looks like")

    applied = 0
    for burst in bursts:
        if conversation.admit(burst.dump, burst.capture, burst.at).applied:
            applied += 1
    assert applied == 0


def test_the_front_panel_change_is_one_burst_and_it_is_the_config(conversation):
    """Captured 2026-08-01 and flagged SUSPECT for exactly this: a MIDI recall
    sends announcement-then-config, and this shows one burst carrying the
    configuration. Pinned as an observation, not as a rule — see the backlog."""
    found = corpus.substantial("front-panel-change")
    assert len(found) == 1
    assert Stream.MAT_POKE in found[0].dump.streams_seen
    decision = conversation.admit(found[0].dump, found[0].capture, found[0].at)
    assert decision.applied
    assert Facet.LABELS in decision.facets
