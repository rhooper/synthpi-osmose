################################################################################
# test_capture_script.py — the per-slot machine in scripts/capture_raw.py.
#
# WHY A SCRIPT GETS TESTS. This one walks 609 slots, takes the scan lock and
# writes to the database that costs twenty audible minutes to rebuild, and every
# way it can go wrong produces a row that looks perfectly fine: a shifted read is
# a real preset with a real name under the wrong address, and a doubled capture
# is a real dump with the announcement stapled to the front of it. Neither can be
# found by looking. So the rules that reject them are exercised here, against a
# fake instrument that reproduces each fault on purpose — the same method
# `tests/test_scanner.py` uses for the lagging device.
#
# The link is faked at the level `capture_slot` actually uses: recall, wait,
# ask, collect. rtmidi is never imported, so this runs anywhere.
################################################################################

import importlib.util
import json
import sys
from pathlib import Path

import mido
import pytest

from osmose.core.state import snapshot_from_dump
from osmose.store.presets import Observation, PresetDatabase, Source
from osmose.wire import haken
from tests import synthetic

FIXTURES = Path(__file__).parent / "fixtures"
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "capture_raw.py"


@pytest.fixture(scope="module")
def script():
    """The script, imported by path.

    REGISTERED IN `sys.modules` BEFORE IT IS EXECUTED, which is not optional
    here: the module declares a dataclass, and resolving its annotations goes
    looking for the class's own module BY NAME. Without the registration that
    lookup returns None and the import fails inside the dataclass machinery,
    which reads as a bug in the script rather than in the way it was loaded.

    Still true under PEP 649 — deferring an annotation changes WHEN it is
    resolved, never how.
    """
    spec = importlib.util.spec_from_file_location("capture_raw", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def config_burst():
    """The generated 710-message configuration dump, as raw byte triples.

    Ends with the channel-16 program change that terminates a dump, which is
    what makes it exactly one burst.
    """
    return json.loads(
        (FIXTURES / "config-dump-beta-formulas.json").read_text())


@pytest.fixture
def announcement():
    """Twenty messages carrying a name and nothing else — what a preset load
    sends BEFORE the configuration."""
    stream = [0xB0 | haken.CH_CONFIG, int(haken.CC.STREAM), int(haken.Stream.NAME)]
    text = [[0xA0 | haken.CH_CONFIG, ord(a), ord(b)]
            for a, b in ("th", "e ", "an", "al", "og")]
    end = [0xB0 | haken.CH_CONFIG, int(haken.CC.STREAM),
           int(haken.Stream.STREAM_END)]
    return [stream, *text, end, [0xC0 | haken.CH_CONFIG, 0]]


class FakeLink:
    """An instrument that answers with whatever the test told it to.

    `answers` is a list of bursts, one per ask; the last is repeated once it
    runs out, so a test that wants the same wrong answer twice says it once.

    `chase_answers` is a SEPARATE map, `{selector: burst}`, for `ask_formula`
    — the chase loop `capture_slot` now runs after the ordinary ask, one
    round trip per formula the cells reference. Keeping it apart from
    `answers` means a test that never sets it gets `[]` back from every
    chase ask (no formula found, nothing appended, `capture_slot`'s older
    behaviour unchanged) rather than replaying the ordinary answer into a
    chase round trip it was never shaped for.
    """

    def __init__(self, answers, *, settles=True, chase_answers=None):
        self.answers = list(answers)
        self.settles = settles
        self.sent: list[str] = []
        self.asks = 0
        self.chase_answers = dict(chase_answers or {})
        self._chasing: int | None = None

    def recall(self, bank, program):
        self.sent.append(f"recall {bank}:{program}")

    def wait_until_finished(self, *, settle, quiet, timeout):
        self.sent.append("wait")
        return self.settles

    def reset(self):
        self.sent.append("reset")

    def ask(self, *, refresh):
        self.sent.append("ask")
        self.asks += 1

    def ask_formula(self, selector):
        self.sent.append(f"ask_formula {selector}")
        self._chasing = selector

    def collect(self, timeout):
        if self._chasing is not None:
            selector, self._chasing = self._chasing, None
            return list(self.chase_answers.get(selector, []))
        if not self.answers:
            return []
        return self.answers[0] if len(self.answers) == 1 else self.answers.pop(0)


def formula_answer(selector, *, note=38, value=2):
    """A minimal, decodable chase answer for ONE formula — `ccFormSel`
    (selector) + one stream-19 poke + terminator, the same shape
    `test_capture_raw.py`'s own `chase_formulas` test verifies against a
    live `decode()` call: the `ccFormSel` message is what attributes the
    stream-19 poke that follows to THIS selector rather than leaving it
    un-owned (`dump.formulas` stays empty without it)."""
    return [
        list(haken.control(haken.CC.FORM_SEL, selector,
                           channel=haken.CH_CONFIG).bytes()),
        list(haken.control(haken.CC.STREAM, 19,
                           channel=haken.CH_CONFIG).bytes()),
        list(mido.Message("polytouch", channel=haken.CH_CONFIG,
                          note=note, value=value).bytes()),  # idFormOp
        list(haken.control(haken.CC.STREAM, 127,
                           channel=haken.CH_CONFIG).bytes()),  # s_StreamEnd
        list(mido.Message("program_change", channel=haken.CH_CONFIG,
                          program=0).bytes()),  # terminator
    ]


@pytest.fixture
def db():
    store = PresetDatabase.load()
    store.record(Observation(Source.SCAN, synthetic.preset("beta")["name"], (30, 1)))
    return store


def capture(script, db, link, bank=30, program=1):
    return script.capture_slot(link, db, bank, program, refresh=False)


# ── The clean case ────────────────────────────────────────────────────────────

def test_a_clean_capture_is_stored_whole(script, db, config_burst):
    verdict, _detail = capture(script, db, FakeLink([config_burst]))
    assert verdict == "stored"

    stored = mido.parse_all(db.raw_for(30, 1))
    assert [list(m.bytes()) for m in stored] == config_burst
    meta = db.raw_meta_for(30, 1)
    assert meta["messages"] == len(config_burst) and meta["bursts"] == 1
    assert 19 in meta["streams"], "ccFormSel was asked first, so the formulas came"


def test_the_preset_itself_is_recorded_too(script, db, config_burst):
    """One dump, one mapping — `observation_from_dump`, the same one the scan
    and the play-through path use. The capture rides on it rather than replacing
    it, so a run fills the names, the labels, the snapshot AND the bytes."""
    capture(script, db, FakeLink([config_burst]))
    row = db.at(30, 1)
    beta = synthetic.preset("beta")
    assert row.name == beta["name"] and row.author == beta["author"]
    assert db.snapshot_for(30, 1)["messages"] == len(config_burst)


def test_nothing_is_transmitted_until_the_device_has_finished(script, db,
                                                              config_burst):
    """NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY — the Osmose needs a
    reboot, not a retry. The wait is also what keeps the answer honest: a
    request that goes out early is answered out of the edit buffer with whatever
    is still loaded."""
    link = FakeLink([config_burst])
    capture(script, db, link)
    assert link.sent.index("wait") < link.sent.index("ask")
    assert link.sent[0].startswith("recall")


def test_what_the_load_volunteered_is_dropped_before_asking(script, db,
                                                            config_burst):
    """A recall makes the device send the configuration unasked, WITHOUT the
    formulas. Leaving it in the buffer would put three bursts in one capture."""
    link = FakeLink([config_burst])
    capture(script, db, link)
    assert "reset" in link.sent[:link.sent.index("ask")]


# ── The faults that produce a plausible-looking row ───────────────────────────

def test_two_bursts_in_one_capture_are_refused(script, db, config_burst,
                                               announcement):
    """THE BANK-34 FAULT. The announcement and the config in one collection: 2x
    the messages, identical streams, the right name — nothing about it reads as
    broken, and it cannot be re-decoded reliably, which is the whole reason to
    keep bytes at all. Counting terminators is what catches it."""
    doubled = announcement + config_burst
    verdict, detail = capture(script, db, FakeLink([doubled]))
    assert verdict == "refused"
    assert "bursts" in detail
    assert db.raw_for(30, 1) is None, "and nothing was written"


def test_a_doubled_first_answer_is_retried_and_the_clean_one_kept(
        script, db, config_burst, announcement):
    """Asking at the wrong moment is answered by asking at a better one."""
    link = FakeLink([announcement + config_burst, config_burst])
    verdict, _ = capture(script, db, link)
    assert verdict == "stored" and link.asks == 2
    assert db.raw_meta_for(30, 1)["bursts"] == 1


def test_an_announcement_alone_is_refused(script, db, announcement):
    """Twenty messages is a name, not a configuration. Storing one would put a
    stub where the preset's state should be — the fault that made a scan fill
    the cache and ordinary use empty it."""
    verdict, detail = capture(script, db, FakeLink([announcement]))
    assert verdict == "refused" and "announcement" in detail
    assert db.raw_for(30, 1) is None


def test_silence_is_refused(script, db):
    verdict, detail = capture(script, db, FakeLink([[]]))
    assert verdict == "refused" and "nothing came back" in detail


def test_a_device_that_never_goes_quiet_is_not_asked_at_all(script, db,
                                                            config_burst):
    """A backstop that fired means the load may still be in flight, and asking
    then reads the preset BEFORE. Better a slot to re-run than a wrong row."""
    link = FakeLink([config_burst], settles=False)
    verdict, _ = capture(script, db, link)
    assert verdict == "late" and link.asks == 0
    assert db.raw_for(30, 1) is None


# ── A name that does not match: a rename, or a shifted read ───────────────────

def test_a_name_the_database_disagrees_with_is_confirmed_before_it_is_kept(
        script, db, config_burst):
    """A rename answers the same way twice. This one does, so it is stored."""
    db.record(Observation(Source.SCAN, "called something else", (30, 1)))
    link = FakeLink([config_burst])
    verdict, _ = capture(script, db, link)
    assert verdict == "stored" and link.asks == 2, "asked again to be sure"
    assert db.at(30, 1).name == synthetic.preset("beta")["name"]


def test_a_read_that_will_not_repeat_itself_is_refused(script, db, config_burst,
                                                       announcement):
    """A DEVICE THAT IS BEHIND, which is how seven of bank 30's first
    thirty-three slots got the previous slot's preset. The row it would write is
    a real preset with a real name under the wrong address, and nothing
    afterwards can tell."""
    db.record(Observation(Source.SCAN, "called something else", (30, 1)))
    link = FakeLink([config_burst, announcement])
    verdict, detail = capture(script, db, link)
    assert verdict == "mismatch" and "behind" in detail
    assert db.raw_for(30, 1) is None


def test_an_unknown_slot_is_captured_without_argument(script, db, config_burst):
    """Nothing to disagree with — an unscanned slot has no name to check
    against, and refusing there would make the run unable to reach new
    presets."""
    verdict, _ = capture(script, db, FakeLink([config_burst]), program=9)
    assert verdict == "stored"
    assert db.at(30, 9).name == synthetic.preset("beta")["name"]


# ── Re-running ────────────────────────────────────────────────────────────────

def test_recapturing_the_same_slot_writes_again_every_time(
        script, db, config_burst):
    """`capture_slot` now sets `Observation.raw_authoritative`, which skips
    the store's own `says_more_than()` idempotency check entirely — the
    caller (`needs_capture`, via `slots_for`) already decided this slot was
    worth visiting before ever touching the instrument, so `_store_raw` no
    longer has anything to compare against and writes unconditionally. What
    used to avoid the rework — an identical re-capture reporting `kept`
    instead of `stored` — is now `slots_for`'s job: a fully-captured slot is
    never walked a second time, so `capture_slot` never sees one. Calling it
    directly, as this test does, bypasses that selection on purpose and
    shows the new floor: every clean capture is `stored`, twice included."""
    assert capture(script, db, FakeLink([config_burst]))[0] == "stored"
    assert capture(script, db, FakeLink([config_burst]))[0] == "stored"


def test_a_rich_capture_does_not_shrink_on_a_second_visit(script, db, config_burst):
    """CRITICAL 1's OWN REGRESSION TEST — confirmed live against the real
    store: `chase_formulas` used to ask only for formulas `missing_formulas`
    found missing, so a slot's SECOND visit — by which point the first visit
    had already read every formula the cells reference — chased NOTHING,
    while `raw_authoritative=True` still forced the write. A 60000-byte,
    23-burst capture from a first visit shrank to 3000 bytes and 2 bursts
    on a second, and the loss was PERMANENT: a complete `formulas` dict
    means `needs_capture` never selects that slot again to fix it.

    The fix makes the chase unconditional — every formula the cells
    reference, every visit — so two visits with the SAME `chase_answers`
    must produce the SAME size capture, never a smaller one.
    """
    cells = script.decode(
        [mido.Message.from_bytes(b) for b in config_burst]).cells
    wanted = script.formulas_used(cells)
    assert wanted, "the fixture must reference at least one formula, or " \
                   "this test proves nothing about the chase"
    answers = {n: formula_answer(n) for n in wanted}
    expected_messages = len(config_burst) + len(wanted) * len(formula_answer(wanted[0]))

    # FIRST VISIT — establishes the rich capture.
    capture(script, db, FakeLink([config_burst], chase_answers=answers))
    first_meta = db.raw_meta_for(30, 1)
    assert first_meta["messages"] == expected_messages, \
        "every chased formula's answer should have landed in the store"
    assert db.formulas_for(30, 1).keys() == {str(n) for n in wanted}, \
        "every formula the cells reference should have been read"

    # SECOND VISIT — same instrument, same answers. Must not shrink.
    capture(script, db, FakeLink([config_burst], chase_answers=answers))
    second_meta = db.raw_meta_for(30, 1)
    assert second_meta["messages"] == expected_messages, \
        "a second visit with the SAME data available must produce the " \
        "SAME size capture — a smaller one is the bug this test guards"
    assert second_meta["messages"] >= first_meta["messages"]
    assert second_meta["bursts"] >= first_meta["bursts"]


def test_needs_capture_selects_a_snapshot_with_no_raw_capture_at_all(
        script, db, config_burst):
    """CRITICAL 2's OWN REGRESSION TEST — confirmed live: `needs_capture`
    used to check only `snapshot is None`, so a slot with a snapshot and
    every formula its cells reference already held read as fully covered
    even with ZERO raw bytes — true of every row in the real library
    before this branch existed, since a snapshot comes from ordinary use
    and a raw capture only from this tool."""
    dump = script.decode([mido.Message.from_bytes(b) for b in config_burst])
    wanted = script.formulas_used(dump.cells)
    assert wanted, "the fixture must reference at least one formula"

    db.record(Observation(
        Source.SCAN, "snapshot only", (30, 2),
        snapshot=snapshot_from_dump(dump),
        formulas={n: {"macros": {}, "config": {}} for n in wanted}))

    assert db.raw_for(30, 2) is None, \
        "precondition: this slot genuinely has no raw capture"
    assert db.formulas_for(30, 2).keys() == {str(n) for n in wanted}, \
        "precondition: every formula the cells reference is already held"

    options = script.argparse.Namespace(banks=None, stream=None, all=False,
                                        limit=None)
    assert (30, 2) in script.slots_for(db, options), \
        "a snapshot plus complete formulas is not a raw capture, and " \
        "the default selection must not treat it as one"


def test_a_redecode_rewrites_the_reading_and_never_the_capture(
        script, db, config_burst, capsys):
    """THE DOOR THE LIVE PATH LEANS ON.

    `redecode` re-reads every stored capture through today's decoder and files
    a fresh snapshot at `clean=True` — which is the whole reason keeping the
    bytes is worth anything. It must not file the capture back: those bytes
    were not collected, they were READ, and a Dump that claimed them would
    re-stamp `raw_meta` from a decode. On a doubled capture that would rewrite
    `bursts` 2 -> 1 and destroy the only marker saying the boundary is wrong.

    `decode()` leaves `Dump.raw` empty for exactly this reason — only the
    collector fills it — so the mapping has nothing to attach and the archive
    is untouched by construction rather than by a guard here.
    """
    capture(script, db, FakeLink([config_burst]))
    held = db.raw_meta_for(30, 1)
    db.record(Observation(Source.SCAN, "the analog", (30, 1),
                          snapshot={"messages": 1}))          # a stub reading

    script.redecode(script.argparse.Namespace(verbose=False))
    capsys.readouterr()

    assert db.snapshot_for(30, 1)["messages"] == len(config_burst), \
        "the re-decode did not rewrite the reading, which is its whole job"
    assert db.raw_meta_for(30, 1) == held, \
        "a re-decode re-filed the capture it was decoding"


# ── The boundary itself, in the read loop ─────────────────────────────────────
# `collect` is where "one burst" is actually decided, and it is the one piece of
# the link a fake instrument cannot reach through `capture_slot`. Driven here
# through a fake rtmidi input, with the two waits shortened.

class FakeInput:
    """rtmidi's `get_message()`: a message and a delta, or None when idle."""

    def __init__(self, messages):
        self.queue = list(messages)

    def get_message(self):
        return (self.queue.pop(0), 0.0) if self.queue else None


def bare_link(script, messages, monkeypatch):
    """A Link with its ports replaced. `__init__` opens rtmidi, which is not
    here and is not what is being tested."""
    monkeypatch.setattr(script, "GRACE_S", 0.02)
    monkeypatch.setattr(script, "NO_TERMINATOR_S", 0.05)
    link = object.__new__(script.Link)
    link.inp = FakeInput(messages)
    link.reset()
    return link


def test_collect_ends_at_the_terminator_and_will_not_take_a_second_burst(
        script, config_burst, announcement, monkeypatch):
    """THE BOUNDARY THE DEVICE PUT THERE. A dump ends with a channel-16 program
    change, and the grace period after it is for stragglers — but a `ccStream`
    is not a straggler, it is the device starting to say something else. Letting
    it in is the doubled capture, arriving one message at a time."""
    link = bare_link(script, config_burst + announcement, monkeypatch)
    assert link.collect(timeout=5.0) == config_burst


def test_a_straggler_inside_the_grace_period_is_still_ours(script, config_burst,
                                                           monkeypatch):
    """...and the grace period is not pointless: anything that is NOT a new
    burst still belongs to the dump that just ended."""
    trailing = [[0xBF, 34, 1]]
    link = bare_link(script, config_burst + trailing, monkeypatch)
    assert link.collect(timeout=5.0) == config_burst + trailing


def test_collect_falls_back_to_silence_when_no_terminator_comes(script,
                                                                monkeypatch):
    """A truncated dump is still worth having, and waiting forever for a
    terminator that is not coming would stall the run on one slot."""
    partial = [[0xBF, 56, 1], [0xAF, 65, 66]]
    link = bare_link(script, partial, monkeypatch)
    assert link.collect(timeout=5.0) == partial


def test_collect_starts_from_empty(script, config_burst, monkeypatch):
    """Whatever the load volunteered is not part of the answer."""
    link = bare_link(script, config_burst, monkeypatch)
    link.messages = [[0xBF, 56, 1]]
    assert link.collect(timeout=5.0) == config_burst


def test_the_slots_a_run_would_visit_come_from_the_database(script, db,
                                                             config_burst):
    """`slots_for`'s default (no `--stream`, no `--all`) is `needs_capture`:
    what has no capture at all, OR whose stored cells still reference a
    formula this database has not read. `config_burst`'s own patch points
    reference eleven distinct formulas (only one of which its own stream 19
    describes — the cursor was parked on just that one when it was taken),
    so a slot is not done until the chase has answered every one of them,
    not merely until it has SOME raw bytes."""
    options = script.argparse.Namespace(banks=None, stream=None, all=False,
                                        limit=None)
    assert script.slots_for(db, options) == [(30, 1)]

    cells = script.decode(
        [mido.Message.from_bytes(b) for b in config_burst]).cells
    wanted = script.formulas_used(cells)
    assert wanted, "the fixture must reference at least one formula, or " \
                   "this test proves nothing about the chase"
    link = FakeLink([config_burst],
                    chase_answers={n: formula_answer(n) for n in wanted})
    capture(script, db, link)
    assert script.slots_for(db, options) == [], \
        "captured, and every formula it uses was chased too"

    options.stream = 19
    assert script.slots_for(db, options) == [], "and this one carried stream 19"
    options.stream = 27
    assert script.slots_for(db, options) == [(30, 1)], "but not that one"
