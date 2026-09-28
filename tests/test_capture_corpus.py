################################################################################
# test_capture_corpus.py — the part of the capture script that JUDGES a capture.
#
# `capture_corpus.py` is mostly hardware and mostly self-testing: its `verify`
# mode replays every committed file and says whether each one shows what its
# scenario is for. What `verify` cannot check is ITSELF, and the verdict is the
# piece that matters most — it is read once, at the instrument, with the Osmose
# still plugged in, and it is the last chance to notice a bad capture before the
# session ends. A verdict that says OK about a file that missed its stimulus is
# worse than no verdict at all, because everything downstream is then asserted
# against it.
#
# THIS FILE COVERS THE `keyboard` SCENARIO ONLY, which is the new one and the
# one with no committed capture to replay yet. The other four have real files
# and `verify` drives them. Stated so that the gap is a decision rather than an
# impression: nothing here tests the recording half, which needs an instrument.
################################################################################

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPT = (Path(__file__).resolve().parents[1] / "scripts"
          / "capture_corpus.py")


@pytest.fixture(scope="module")
def script():
    """The script, imported by path — see test_capture_script.py for why the
    `sys.modules` registration happens before execution."""
    spec = importlib.util.spec_from_file_location("capture_corpus", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def capture(messages: list[list[int]], port: str = "") -> dict:
    """A capture in the on-disk shape, with the timestamps a verdict ignores.

    `port` defaults to EMPTY, which is deliberately the case where the verdict
    cannot tell which of the Osmose's two wires this came off — and it then
    applies every check, because the port-dependent exemptions below must never
    be reachable by a file that simply forgot to say.
    """
    return {"head": {"scenario": "keyboard", "port": port},
            "messages": [[index * 0.01, raw] for index, raw in enumerate(messages)]}


# A performance with every dimension in it, played on two member channels.
def performance() -> list[list[int]]:
    return [
        [0x91, 60, 40],           # ch2 note on, soft
        [0xB1, 87, 64], [0xB1, 74, 90],
        [0xE1, 0x00, 0x50],
        [0xD1, 100],
        [0x92, 64, 120],          # ch3 note on, hard
        [0xD2, 80],
        [0x81, 60, 0],
        [0x82, 64, 0],
    ]


def test_a_capture_with_every_dimension_in_it_is_accepted(script):
    good, why = script.verdict("keyboard", capture(performance()), {"harvested": []})
    assert good, why
    assert "2 channel(s)" in why and "2 distinct" in why


# ── The port decides what counts as a complete capture ────────────────────────
#
# Added 2026-08-02, when four captures — two ports x two `External MIDI Mode`
# settings — settled two questions this verdict had been refusing to guess at.
# The exemptions below are narrow on purpose: each one is a measured property
# of ONE wire, and an unnamed port gets none of them.

def test_ONE_VELOCITY_IS_ACCEPTED_ON_THE_HAKEN_PORT_AND_NOWHERE_ELSE(script):
    """It used to be refused everywhere, and refusing was right at the time.

    A file with one velocity in it cannot tell "the instrument sends a fixed
    value" from "the player struck every key the same" — so it was evidence for
    neither. What settled it was varying the WIRE rather than looking harder at
    one file: 303 note-ons off the Haken port are 127 in both modes, and the
    same hands minutes later on the play port produced 40 and 47 distinct
    values. So on the Haken port a single velocity is the instrument being
    itself; on the play port the old ambiguity stands untouched.
    """
    flat = [raw if raw[0] & 0xF0 != 0x90 else [raw[0], raw[1], 127]
            for raw in performance()]

    good, why = script.verdict("keyboard", capture(flat, "Osmose Haken"),
                               {"harvested": []})
    assert good, why
    assert "fixed, as the Haken port always is" in why

    good, why = script.verdict("keyboard", capture(flat, "Osmose Play"),
                               {"harvested": []})
    assert not good and "velocity spread" in why

    good, why = script.verdict("keyboard", capture(flat), {"harvested": []})
    assert not good and "velocity spread" in why, \
        "a capture that does not name its port gets no exemption"


def test_ONE_CHANNEL_IS_ACCEPTED_ON_THE_PLAY_PORT_AND_NOWHERE_ELSE(script):
    """`classic MIDI` on the play port puts everything on channel 1, by design.

    That is the mode working rather than a thin capture — `keyboard-classic-play`
    is 74 notes, all on channel 1, and it is a correct recording of what asking
    for classic MIDI means. On the Haken port one channel would still be a
    capture nobody played a chord into: it is 2-13 in BOTH modes, because
    `External MIDI Mode` does not reach that wire at all.
    """
    # Every dimension, two velocities, ONE channel — so the only thing this
    # capture is short of is the chord, which is the whole subject here.
    one_channel = [raw for raw in performance() if (raw[0] & 0x0F) != 2]
    one_channel += [[0x91, 64, 120], [0xD1, 80], [0x81, 64, 0]]

    good, why = script.verdict("keyboard", capture(one_channel, "Osmose Play"),
                               {"harvested": []})
    assert good, why

    good, why = script.verdict("keyboard", capture(one_channel, "Osmose Haken"),
                               {"harvested": []})
    assert not good and "more than one member channel" in why


@pytest.mark.parametrize("name, expected", [
    ("Osmose Haken", True),
    ("Osmose Play", False),
    ("Osmose:Osmose  28:1", True),      # ALSA sub-port 1 is the Haken port
    ("Osmose:Osmose  28:0", False),
    ("Osmose Port 2", None),            # ...but Port 2 is the Haken one HERE
    ("Osmose Port 1", None),
    ("", None),
])
def test_naming_the_port_REFUSES_where_the_two_conventions_disagree(script, name,
                                                                    expected):
    """A trailing 1 means opposite things on the two hosts this project uses.

    Linux enumerates the Haken port as ALSA sub-port 1; this Mac enumerates it
    as `Osmose Port 2`, Expressive E's own numbering, which makes `Port 1` the
    play port. A rule that read the last character would be right half the time
    and silently wrong the other half — in a FILENAME, which is the one place a
    later reader cannot check it against anything. So it returns None and the
    capture asks.
    """
    assert script._is_haken(name) is expected


def test_a_capture_WITH_NO_NOTE_ON_IS_REFUSED(script):
    """The failure this scenario is most likely to have.

    A keyboard capture is pure listening for a fixed window, so a window in
    which nobody played is indistinguishable from a broken port by looking at
    the file. Two wrong conclusions in this project came from watch windows in
    which nothing actually happened, which is why the message names the tool
    that tells the two apart rather than merely reporting an absence.
    """
    silence = capture([[0xBF, 111, 0], [0xBF, 111, 0]])
    good, why = script.verdict("keyboard", silence, {"harvested": []})
    assert not good
    assert "NO NOTE-ON" in why and "sniff_keys" in why


@pytest.mark.parametrize("drop, missing", [
    ([0xE1], "bend"),
    ([0xD1, 0xD2], "pressure"),
])
def test_a_capture_missing_a_DIMENSION_is_refused_and_says_which(script,
                                                                 drop, missing):
    """A partial capture is real bytes and must be kept — but it must not be
    filed as though it answered for a dimension it never shows.

    That is exactly how a corpus comes to be trusted for more than it says,
    which is the fault `tests/corpus.py`'s own header was written about.
    """
    thinned = [raw for raw in performance() if raw[0] not in drop]
    good, why = script.verdict("keyboard", capture(thinned), {"harvested": []})
    assert not good
    assert missing in why


def test_one_member_channel_is_not_enough(script):
    """A chord is what says how the instrument allocates channels, and that is
    half of what this capture is for — the protocol document says members are
    2-15 and every recall capture releases 1-12, and nobody has reconciled
    them."""
    one_channel = [raw for raw in performance() if (raw[0] & 0x0F) != 2]
    good, why = script.verdict("keyboard", capture(one_channel), {"harvested": []})
    assert not good
    assert "more than one member channel" in why


def test_sData_IS_NOT_COUNTED_AS_PLAYING(script):
    """0xAF is the Haken bulk carrier, and a report that counted it would call
    every configuration dump a performance."""
    found = script._playing(capture([[0xAF, 60, 100]] * 50 + performance()))
    assert found["sdata"] == [15] * 50
    assert found["poly"] == []


def test_a_note_on_at_velocity_zero_is_counted_as_a_RELEASE(script):
    """...or a capture of somebody playing legato reads as having no releases
    in it at all, and gets refused for missing a dimension it is full of."""
    found = script._playing(capture([[0x91, 60, 100], [0x91, 60, 0]]))
    assert len(found["note_on"]) == 1
    assert found["note_off"] == [(1, 60)]


def test_the_report_names_the_member_channels_ONE_BASED(script):
    """The instrument, its manual and the protocol document all count from 1.

    A report printed beside a hardware session that counted from 0 would have
    somebody reading `[1, 2]` for what the Osmose calls channels 2 and 3 — and
    the whole question this capture answers is WHICH channels it uses.
    """
    lines = script._describe_playing(capture(performance()))
    assert any("member channels used (1-based): [2, 3]" in line for line in lines)


# ── The expected-suspect table ────────────────────────────────────────────────

def test_every_EXPECTED_SUSPECT_names_a_capture_that_EXISTS(script):
    """An exemption for a file that is not there exempts nothing.

    It is the shape `CLAUDE.md` warns about twice — an assertion of the form
    "X is not in the output" dies quietly when X stops being possible, and a
    group whose subject was deleted passes trivially. A stale exemption is
    worse than either, because it is waiting to wave through a real fault in a
    capture somebody re-recorded under the same name.
    """
    corpus = {p.stem for p in script.CORPUS.glob("*.json")}
    corpus |= {p.stem for p in script.PERFORMANCES.glob("*.json")}
    for name in script.EXPECTED_SUSPECT:
        assert name in corpus, (
            f"{name} is exempted from the corpus verdict and no such capture "
            f"exists; the entry is stale")


def test_every_EXPECTED_SUSPECT_says_WHY_and_cites_something(script):
    """The reason is the whole value of the entry.

    `verify` used to end every suspect run with *"re-record them at the
    instrument; a corpus that lies is worse than no corpus"* — advice that for
    all three of these would have destroyed the evidence or sent somebody
    hunting for a message this instrument does not send. An exemption with no
    stated reason is indistinguishable from somebody silencing a check they
    did not want to read.
    """
    for name, why in script.EXPECTED_SUSPECT.items():
        assert len(why) > 80, f"{name}'s exemption does not explain itself"
        # It must point at something outside this file — the documentation, or
        # the mechanism. An exemption that only asserts is one nobody can check.
        assert any(k in why for k in ("CLAUDE.md", "port", "trigger", "fault")), (
            f"{name}'s exemption cites nothing a reader could go and verify")
