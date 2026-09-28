################################################################################
# corpus.py — the replay corpus, as something a test can drive.
#
# `tests/fixtures/corpus/` holds four timestamped captures of the real
# instrument: a recall's double burst, a front-panel change, a poll/recall
# collision and a scan segment. They were taken so that the conversation could
# be asserted against REAL TIMING rather than invented timing.
#
# ─── AND UNTIL NOW NOTHING READ THEM ─────────────────────────────────────────
#
# That is the finding this file exists because of, and it is worth stating
# plainly: the corpus was captured, committed, verified — and every test of the
# conversation went on constructing its own dumps. So the tests agreed with the
# code about what an announcement looks like, and both were wrong, and the file
# that could have said so was sitting in the tree unopened.
#
# What the instrument actually sends — measured on a real recall, and the
# shape the generated `recall-double-burst.json` keeps (2026-09-28; the
# measured capture itself is vendor data and left the tree):
#
#     burst 0 —  ~30 messages, streams [0, 1], the preset's name,
#                control text 'C=…'                         <- TAGS ONLY
#     burst 1 — ~700 messages, streams [0, 1, 5, 6, 12, 14, 15, 20],
#                control text 'i=… ii=… … A=<author>'
#
# The announcement DOES carry `s_ConText`. It carries a TRUNCATED one — the
# tags, and neither the six macro labels nor the author — which is worse than
# carrying none, because it passes every guard written as "did it tell us the
# text?" while holding almost nothing.
#
# ─── HOW TO USE IT ───────────────────────────────────────────────────────────
#
#     for burst in bursts("recall-double-burst"):
#         decision = conversation.admit(burst.dump, burst.capture, burst.at)
#
# The gap between bursts is the instrument's own, so `burst.at` is real elapsed
# time and anything with a window in it — the storm limiter above all — is being
# asked the question the panel actually asks.
#
# ─── TWO KINDS OF EVIDENCE, TWO DIRECTORIES ──────────────────────────────────
#
# `fixtures/corpus/` is CONVERSATIONS ABOUT DUMPS. Every file in it is the
# instrument answering, or volunteering, a configuration — and several tests
# assert its shape: `scenarios()` against a named list, the config/announcement
# split at 10 and 3, and "not one voice comes out of any of it".
#
# `fixtures/keyboard/` is PERFORMANCES — somebody playing, with no dump in the
# file at all. They were dropped into the corpus directory when they were first
# captured, and the three assertions above all failed at once, correctly: they
# exist to catch the corpus silently changing shape and it had. Loosening them
# to tolerate a performance would have defeated each of them. So the two live
# apart, and `scenarios()` still means what it has always meant.
#
# THE NAMES STATE THE PORT, because that is the whole finding: velocity is a
# property of the PORT, not of the mode. `keyboard-mpe-haken` and
# `keyboard-mpe-play` are the same hands on the same instrument at the same
# setting, and they disagree about what a note weighs. A capture whose name does
# not say which wire it came off is not evidence about the instrument.
################################################################################

import json
from dataclasses import dataclass
from pathlib import Path

import mido

from osmose.wire.collector import CaptureInfo
from osmose.wire.dump import Dump, decode

FIXTURES = Path(__file__).resolve().parent / "fixtures"

#: Conversations about dumps. `scenarios()` is asserted against a named list.
CORPUS = FIXTURES / "corpus"

#: Performances — somebody playing, no dump anywhere in the file. See the
#: header for why these are not corpus members.
PERFORMANCES = FIXTURES / "keyboard"

#: What counts as the end of a burst. The instrument's own gap between the
#: announcement and the config is over a second; the gap WITHIN a burst is
#: milliseconds. 0.4 s sits between them with room either side.
BURST_GAP_S = 0.4


@dataclass(frozen=True)
class Burst:
    """One transmission from the instrument, with the time it finished."""

    index: int
    at: float
    messages: list
    dump: Dump
    capture: CaptureInfo

    @property
    def streams(self) -> list[int]:
        return sorted(int(s) for s in self.dump.streams_seen)


def scenarios() -> list[str]:
    """The conversations. NOT the performances — see the header."""
    return sorted(p.stem for p in CORPUS.glob("*.json"))


def performances() -> list[str]:
    """The captures of somebody playing, named `keyboard-<mode>-<port>`."""
    return sorted(p.stem for p in PERFORMANCES.glob("*.json"))


def load(name: str) -> dict:
    """Either kind, by name. The two directories cannot collide — every
    performance is named `keyboard-…` and no conversation is."""
    for directory in (CORPUS, PERFORMANCES):
        path = directory / f"{name}.json"
        if path.is_file():
            return json.loads(path.read_text())
    raise FileNotFoundError(f"no capture {name!r}; there are "
                            f"{scenarios()} and {performances()}")


def bursts(name: str, *, solicited: bool = False,
           first_capture_id: int = 1) -> list[Burst]:
    """Split a scenario into the transmissions the instrument made.

    `capture.id` counts up per burst, which is what the collector does — so the
    horizon rule can be exercised against real bursts rather than against
    numbers a test chose.
    """
    data = load(name)
    grouped: list[list[tuple[float, mido.Message]]] = []
    current: list[tuple[float, mido.Message]] = []
    previous: float | None = None

    for at, raw in data["messages"]:
        if previous is not None and at - previous > BURST_GAP_S:
            grouped.append(current)
            current = []
        current.append((at, mido.Message.from_bytes(bytes(raw))))
        previous = at
    if current:
        grouped.append(current)

    found = []
    for index, group in enumerate(grouped):
        messages = [message for _at, message in group]
        found.append(Burst(
            index=index,
            at=group[-1][0],
            messages=messages,
            dump=decode(messages),
            capture=CaptureInfo(id=first_capture_id + index,
                                opened_at=group[0][0],
                                solicited=solicited),
        ))
    return found


def substantial(name: str, *, minimum: int = 5) -> list[Burst]:
    """Only the bursts big enough to be a statement about anything.

    Some captures begin with a handful of one-message strays — a heartbeat, a
    CC 117 ping — which are not transmissions in the sense this file cares
    about and would otherwise each be counted as their own burst.
    """
    return [burst for burst in bursts(name) if len(burst.messages) >= minimum]
