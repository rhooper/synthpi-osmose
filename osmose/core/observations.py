################################################################################
# observations.py — the single dump -> record mapping.
#
# v1 wrote this twice. `Scanner._entry` (scanner.py:294) and `MidiLink._remember`
# (midi_link.py:759) each parsed the same control text into the same six fields,
# and they had already drifted: only the second was guarded on `_clean_recall`,
# so a scan's snapshot was always kept and a play-through's only sometimes. Both
# behaviours are correct. The fact that they were expressed in two functions is
# what would have made the NEXT divergence invisible.
#
# So there is one function here, it is pure, and what differs between the two
# callers is data on the instruction rather than code in a second copy.
################################################################################

from dataclasses import dataclass

from ..store.presets import Observation, RawCapture, Source
from ..wire.dump import Dump
from .state import (
    macro_driven_by_pedal2,
    parse_author,
    parse_macro_labels,
    parse_tags,
    snapshot_from_dump,
)

# The six macro slots the control text can name. Fixed by the protocol —
# HakenMidi.h's ccI..ccVI — not by anything on the panel.
MACRO_SLOTS = 6


@dataclass(frozen=True)
class RecordInstruction:
    """What the conversation decided about a dump, as far as the store cares.

    This is §4.2's `RecordInstruction` WITH `source` ADDED, and A5's
    `core/conversation.py` should import it from here rather than declaring a
    second one. The architecture document gives it `slot` and `clean` only, on
    the reasoning that `slot` is known exactly when the dump answers our own
    recall — which is true of the two dump paths and cannot tell either of them
    from a SCAN. §5's authority table is keyed on the source, so the source has
    to travel; deriving it from `slot is None` would silently file all 640 of a
    scan's answers as RECALL_ANSWER, which happens to carry the same authority
    today and would be a lie in the log the first time anybody read one.

    `slot` is None for a dump we did not ask for: a config dump reports what is
    loaded and never where it came from.

    `clean` means the dump is worth keeping as a snapshot — "this is what the
    preset loads AS", not "this is what it looked like the last time somebody
    was in it". It is set by a recall and cleared by the first touch of any
    control, so exactly one dump per recall can be kept. Without it the idle
    poll would file somebody's half-hour-old tweak as the preset's own state,
    the next recall would paint that, and the device would contradict it 1.4 s
    later.

    IT GOVERNS THE RAW CAPTURE TOO, and that is one flag rather than two on
    purpose: the bytes filed and the reading filed have to be the SAME dump.
    Keeping raw more freely than the snapshot reads as harmless and is not —
    `capture_raw.py redecode` writes a snapshot out of every stored capture at
    `clean=True`, so a capture taken from a dump too dirty to cache would come
    back through that door as the preset's load state, and the rule would have
    been undone one layer down rather than broken.
    """

    source: Source
    slot: tuple[int, int] | None = None
    clean: bool = False


def observation_from_dump(dump: Dump, instruction: RecordInstruction) -> Observation | None:
    """What this dump says about the preset that is loaded, as one record.

    None when the dump names no preset — an announcement that carried nothing,
    a slot that answered with silence. That is NOT the same as "this slot is
    empty", which is a positive fact with an address on it and belongs to the
    caller that knows the address; see `Scanner._record`.

    An empty slot does not blank the name at the device end either: selecting a
    slot that holds nothing leaves the previous preset loaded, so the dump comes
    back describing THAT preset and the slot looks occupied. Nothing here can
    tell the difference — the scanner's fingerprint comparison is what does.
    """
    name = (dump.preset_name or "").strip()
    if not name:
        return None

    macros = parse_macro_labels(dump.control_text)
    return Observation(
        source=instruction.source,
        name=name,
        slot=instruction.slot,
        author=parse_author(dump.control_text),
        tags=tuple(parse_tags(dump.control_text)),
        macros=tuple(macros.get(n, "") for n in range(1, MACRO_SLOTS + 1)),
        slider_macro=macro_driven_by_pedal2(dump),
        # The whole dump, so a later recall of this preset can paint its knobs
        # at the moment of the tap instead of a second and a half afterwards.
        # A SCAN IS THE CHEAPEST PLACE TO LEARN THIS and it costs nothing
        # extra: the dump was already captured, already decoded, and used to be
        # discarded once its name and labels had been read out of it.
        snapshot=snapshot_from_dump(dump) if instruction.clean else None,
        raw=capture_of(dump) if instruction.clean else None)


def capture_of(dump: Dump) -> RawCapture | None:
    """The bytes this dump was made from, as the store wants them.

    None when the dump was not made from bytes we have — a Dump rebuilt from a
    snapshot, or one re-read from the archive by `capture_raw.py redecode`. It
    is `None` rather than an empty capture because absence and emptiness are
    different answers everywhere else in this path, and `raw IS NULL` has to go
    on meaning "never recorded".

    THIS DOES NOT JUDGE WHETHER THE CAPTURE IS WORTH KEEPING, and must not
    start to. That rule is `RawCapture.says_more_than`, stated once in the
    store with a reason beside every clause — a capture may not lose a stream,
    more streams beat fewer, fewer bursts beat more, more messages beat fewer —
    and it is what makes an announcement unable to overwrite a config whoever
    offers it, and a re-capture of something already held write nothing at all.
    Duplicating any part of that judgement here is how the two would drift.
    What this does is FEED it: the three facts it compares on travel beside the
    blob, because the store may not import a decoder to work them out itself.

    `bursts` is taken from the terminator count rather than written as 1. A
    collection closes ON the first terminator, so a live capture is
    single-burst by construction — but that is a fact about `wire/collector.py`
    which this file cannot check, and stating it as a constant here is how it
    would go on being claimed after it stopped being true. `max(1, ...)` covers
    a truncated dump, which is one burst that never ended.
    """
    if not dump.raw:
        return None
    return RawCapture(data=dump.raw, messages=dump.message_count,
                      streams=tuple(sorted(dump.streams_seen)),
                      bursts=max(1, dump.terminators))


def empty_slot(slot: tuple[int, int], source: Source = Source.SCAN) -> Observation:
    """"This slot was looked at and holds nothing."

    A record with no name is what stops a resumed scan retrying every gap for
    ever, and on some banks the gaps are nearly all of it.
    """
    return Observation(source=source, name=None, slot=slot)
