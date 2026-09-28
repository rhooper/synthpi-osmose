#!/usr/bin/env python3
"""Read a captured loop the way a person debugging one actually wants to:
decoded, summarised, and — if asked — written back out with the forbidden
traffic gone. NO HARDWARE, NO NETWORK — it opens a JSON file.

    python3 scripts/clean_loop_capture.py list
    python3 scripts/clean_loop_capture.py summary keyboard-mpe-globalbend-haken
    python3 scripts/clean_loop_capture.py summary tests/fixtures/looper/keyboard-mpe-globalbend-haken.json
    python3 scripts/clean_loop_capture.py read FILE --tail 40
    python3 scripts/clean_loop_capture.py read FILE --stripped     # only what strip_forbidden would remove
    python3 scripts/clean_loop_capture.py read FILE --channel 3 --all
    python3 scripts/clean_loop_capture.py clean FILE --out /tmp/cleaned.json

WHY THIS EXISTS. `TODO.md`'s own queued entry (2026-08-06) tangles two
questions together: whether the LOOPER stays as a playing feature (still
open, not this tool's concern) and whether the raw wire-level capture
underneath it is independently useful for DEBUGGING regardless — the
owner's own words: "still not sure on the loop feature, but it is
interesting for debugging." This answers only the second one. It touches
nothing under `tests/fixtures/` — every fixture there stays exactly as
committed, because this project's own rule is that a capture nobody replays
is not evidence, and pruning one was never asked for.

WHAT A "RAW LOOP CAPTURE" IS, HERE. Not a `Take` object on disk — nothing in
this project persists one of those yet (`probe_looper.py record` plays it
straight back to the instrument and exits, keeping nothing). It is the JSON
shape every capture in this repository already shares —
`scenario`/`port`/`notes`/`message_count`/`duration_s`/`sent`/`messages` —
the same shape `tests/corpus.py`'s `load()` and `tests/test_looper.py`'s own
`_load_looper_fixture` read, and the same shape `scripts/ring.py
json` writes out of a live ring dump. A FILE argument may be a path to one
of these, or a bare name — resolved the same two places
`probe_looper.py verify` draws its own material from,
`tests/fixtures/looper/<name>.json` first and `tests/fixtures/keyboard/
<name>.json` second — so `summary keyboard-mpe-globalbend-haken` needs no
path typed out.

DECODING AND FILTERING ARE NOT RE-IMPLEMENTED HERE. `describe()` — one
message's own bytes turned into one readable line, `ch3 note on 60 v90` —
comes straight from `osmose/wire/ring.py`, the same function the MIDI ring
pane reads with. `strip_forbidden`, `note_onsets`, `MEMBER_CHANNELS` and the
`Recorder` used to rebuild a `Take` from a capture's own `messages` array
come straight from `osmose/core/looper.py` — the identical objects `Engine`
and `probe_looper.py` build a take out of, constructed the exact way
`tests/test_looper.py`'s own `_fed_recorder_from` does. This file adds a way
to LOOK at what they already compute, not a second opinion about what they
compute.

`clean` NEVER OVERWRITES ITS INPUT AND NEVER WRITES UNDER `tests/fixtures/`,
enforced rather than merely intended — both are checked before anything is
written, whatever `--out` resolves to. Its output is labelled
`"scenario": "loop-cleaned"`, honestly, rather than reusing `ring.py`'s own
`corpus_json` (which would stamp `"scenario": "ring"` on a file that may
never have gone near a ring at all — the same honest-provenance argument the
WIRE pane's fourth, proxied state was built on).

Created 2026-08-06, alongside the TODO entry it answers.
"""

import argparse
import json
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from osmose.core.looper import (
    MEMBER_CHANNELS,
    Recorder,
    Take,
    note_onsets,
    strip_forbidden,
)
from osmose.wire.ring import describe
from osmose.wire.router import (
    is_editor_channel,
    is_forbidden_outbound,
)

ROOT = Path(__file__).resolve().parents[1]
FIXTURES_ROOT = ROOT / "tests" / "fixtures"
LOOPER_FIXTURES = FIXTURES_ROOT / "looper"
KEYBOARD_FIXTURES = FIXTURES_ROOT / "keyboard"


# ── Reading a capture ────────────────────────────────────────────────────

def resolve_capture(spec: str) -> Path:
    """`spec` as a path, or a bare name looked up the way
    `probe_looper.py verify` finds its own material: first
    `tests/fixtures/looper/<name>.json`, then `tests/fixtures/keyboard/
    <name>.json`. Raises with both places named — a debugging tool that
    fails silently defeats its own purpose."""
    direct = Path(spec)
    if direct.is_file():
        return direct
    for directory in (LOOPER_FIXTURES, KEYBOARD_FIXTURES):
        candidate = directory / f"{spec}.json"
        if candidate.is_file():
            return candidate
    raise FileNotFoundError(
        f"no capture {spec!r} — not a file, and not in {LOOPER_FIXTURES} "
        f"or {KEYBOARD_FIXTURES}")


def load_capture(path: Path) -> dict:
    return json.loads(path.read_text())


def take_from_messages(messages: list) -> Take:
    """Rebuild a `Take` from a capture's own `messages` array — the exact
    construction `tests/test_looper.py`'s `_fed_recorder_from` uses, so a
    fixture read here and the same fixture read by the test suite build
    byte-for-byte the same `Take`."""
    rec = Recorder()
    rec.begin(0.0)
    last_at = 0.0
    for at, raw in messages:
        last_at = at
        rec.feed(mido.Message.from_bytes(bytes(raw)), at)
    return rec.end(last_at + 0.1)


# ── The summary pass ─────────────────────────────────────────────────────

@dataclass(frozen=True)
class Summary:
    messages: int
    duration_s: float
    note_onset_count: int
    note_span: tuple[float, float] | None
    distinct_notes: int
    channel_counts: dict[int, int]      # zero-based wire channel -> count
    type_counts: dict[str, int]
    forbidden_count: int                # is_forbidden_outbound: CC 117/114
    editor_channel_count: int           # is_editor_channel: channel 15/16
    kept: int                           # len(strip_forbidden(take))


def summarize(take: Take) -> Summary:
    """Note onsets (via `note_onsets`, never re-derived), channel usage
    over the 13 member channels, a message-type histogram, and what
    `strip_forbidden` would remove and why.

    `kept` comes from `len(strip_forbidden(take))` — the real filter, run —
    rather than `messages - forbidden - editor_channel`, because a message
    could in principle be caught by BOTH predicates (a CC 117 arriving on
    channel 16, say) and subtracting the two counts would double-remove it.
    `forbidden_count`/`editor_channel_count` are kept only for the
    human-readable "why", using the identical predicates `strip_forbidden`
    itself is built from.
    """
    channel_counts: dict[int, int] = {}
    type_counts: dict[str, int] = {}
    forbidden = 0
    editor = 0
    for message, _offset in take.events:
        channel = getattr(message, "channel", None)
        if channel is not None:
            channel_counts[channel] = channel_counts.get(channel, 0) + 1
        kind = getattr(message, "type", "unknown")
        type_counts[kind] = type_counts.get(kind, 0) + 1
        if is_forbidden_outbound(message):
            forbidden += 1
        if is_editor_channel(message):
            editor += 1

    onsets = note_onsets(take)
    span = (onsets[0][1], onsets[-1][1]) if onsets else None
    distinct = len({note for note, _at in onsets})

    return Summary(
        messages=len(take),
        duration_s=take.duration_s,
        note_onset_count=len(onsets),
        note_span=span,
        distinct_notes=distinct,
        channel_counts=channel_counts,
        type_counts=type_counts,
        forbidden_count=forbidden,
        editor_channel_count=editor,
        kept=len(strip_forbidden(take)),
    )


def render_summary(summary: Summary, *, source: str, port: str) -> str:
    lines = [source, f"  port: {port}"]
    lines.append(f"  {summary.messages:,} messages, "
                 f"{summary.duration_s:.2f}s recorded")

    if summary.note_onset_count:
        lo, hi = summary.note_span
        lines.append(f"  note onsets: {summary.note_onset_count} "
                     f"({summary.distinct_notes} distinct pitches), "
                     f"{lo:.2f}s .. {hi:.2f}s")
    else:
        lines.append("  note onsets: none")

    lines.append("")
    lines.append(f"  channel usage ({len(MEMBER_CHANNELS)} member "
                 "channels, wire channels 2-14):")
    used = 0
    for zero_based in MEMBER_CHANNELS:
        count = summary.channel_counts.get(zero_based, 0)
        if count:
            used += 1
        lines.append(f"    ch{zero_based + 1:<3} {count:>8,} messages")
    lines.append(f"  {used} of {len(MEMBER_CHANNELS)} member channels "
                 "carry anything")

    macro = summary.channel_counts.get(0, 0)
    editor15 = summary.channel_counts.get(14, 0)
    editor16 = summary.channel_counts.get(15, 0)
    if macro or editor15 or editor16:
        lines.append("")
        lines.append("  outside the member range:")
        if macro:
            lines.append(f"    ch1  (macro)           {macro:>8,} messages")
        if editor15:
            lines.append(f"    ch15 (editor/config)   {editor15:>8,} messages")
        if editor16:
            lines.append(f"    ch16 (editor/config)   {editor16:>8,} messages")

    lines.append("")
    lines.append("  message types:")
    for kind, count in sorted(summary.type_counts.items(),
                              key=lambda kv: -kv[1]):
        lines.append(f"    {kind:<16} {count:>8,}")

    lines.append("")
    if summary.forbidden_count or summary.editor_channel_count:
        pct = summary.kept / summary.messages if summary.messages else 0.0
        lines.append(
            f"  strip_forbidden: RAW — {summary.forbidden_count} forbidden "
            f"CC (117/114) + {summary.editor_channel_count} editor-channel "
            f"(15/16) message(s) would be removed; {summary.kept:,} of "
            f"{summary.messages:,} kept ({pct:.1%}). Run `clean` to write "
            "the stripped version out.")
    else:
        lines.append(
            f"  strip_forbidden: nothing to strip — already clean, or "
            "never carried CC117/114 or channel 15/16 traffic "
            f"({summary.kept:,} of {summary.messages:,} kept).")
    return "\n".join(lines)


# ── Commands ──────────────────────────────────────────────────────────────

def cmd_list(_args) -> int:
    """NO HARDWARE — what committed loop captures exist under
    `tests/fixtures/looper/`. A bare name from this listing works directly
    as `summary`/`read`/`clean`'s FILE argument."""
    found = sorted(LOOPER_FIXTURES.glob("*.json"))
    if not found:
        print(f"no captures in {LOOPER_FIXTURES}")
        return 0
    for path in found:
        data = load_capture(path)
        count = data.get("message_count", len(data.get("messages", [])))
        duration = data.get("duration_s", 0.0)
        note = next(iter(data.get("notes", "").splitlines()), "")
        print(f"{path.stem:<42} {count:>7,} msgs  {duration:>7.1f}s")
        if note:
            print(f"    {note[:110]}{'...' if len(note) > 110 else ''}")
    return 0


def cmd_summary(args) -> int:
    path = resolve_capture(args.capture)
    data = load_capture(path)
    messages = data.get("messages", [])
    claimed = data.get("message_count")
    if claimed is not None and claimed != len(messages):
        print(f"NOTE: {path} claims message_count={claimed} but carries "
              f"{len(messages)} — reading what is actually there.",
              file=sys.stderr)

    take = take_from_messages(messages)
    summary = summarize(take)
    print(render_summary(summary, source=str(path),
                         port=data.get("port", "unknown port")))
    if data.get("scenario") == "loop-cleaned":
        print("\n  (this file is itself a cleaned export written by this "
              "tool — see its own \"source\" field)")
    return 0


def cmd_read(args) -> int:
    path = resolve_capture(args.capture)
    data = load_capture(path)
    take = take_from_messages(data.get("messages", []))
    port = data.get("port", "unknown port")

    print(f"{path}")
    print(f"  port: {port}, {len(take):,} messages, {take.duration_s:.2f}s")
    print()

    rows = []
    for message, offset in take.events:
        if args.channel is not None and getattr(
                message, "channel", None) != args.channel - 1:
            continue
        text = describe(bytes(message.bytes()))
        if args.grep and args.grep.lower() not in text.lower():
            continue
        forbidden = is_forbidden_outbound(message)
        editor = is_editor_channel(message)
        would_strip = forbidden or editor
        if args.stripped and not would_strip:
            continue
        if args.kept and would_strip:
            continue
        rows.append((offset, text, would_strip))

    shown = rows if args.all else rows[-args.tail:]
    print(f"— {len(shown)} of {len(rows)} matching, oldest first —")
    for offset, text, would_strip in shown:
        tag = "  [STRIP]" if would_strip else ""
        print(f"{offset:9.3f}  {text}{tag}")
    if not shown:
        print("(nothing matched)")
    return 0


def cmd_clean(args) -> int:
    """Write `strip_forbidden(take)` back out in the same general shape
    every capture in this repository already uses, labelled
    `"scenario": "loop-cleaned"` so a later reader knows exactly where it
    came from. Refuses to run before checking either safety condition, not
    merely intending to honour them."""
    path = resolve_capture(args.capture)
    data = load_capture(path)
    take = take_from_messages(data.get("messages", []))

    out_path = Path(args.out).resolve()
    if out_path == path.resolve():
        print("refusing: --out must not be the input file", file=sys.stderr)
        return 2
    if out_path == FIXTURES_ROOT or FIXTURES_ROOT in out_path.parents:
        print(f"refusing: {out_path} is under {FIXTURES_ROOT} — a cleaned "
              "export never writes there. Pick a different --out.",
              file=sys.stderr)
        return 2
    if out_path.exists() and not args.force:
        print(f"{out_path} already exists — pass --force to overwrite",
              file=sys.stderr)
        return 2

    summary = summarize(take)
    cleaned = strip_forbidden(take)
    removed = summary.messages - summary.kept
    port = data.get("port") or args.port or "unknown port"
    notes = (
        f"cleaned by scripts/clean_loop_capture.py from {path.name}: "
        f"strip_forbidden removed {summary.forbidden_count} forbidden CC "
        f"(117/114) and {summary.editor_channel_count} editor-channel "
        f"(15/16) message(s) — {removed} of {summary.messages} total, "
        f"{summary.kept} kept. See osmose/core/looper.py's own header for "
        "what each refusal covers.")

    payload = {
        "scenario": "loop-cleaned",
        "captured": datetime.now().isoformat(timespec="seconds"),
        "source": str(path),
        "port": port,
        "notes": notes,
        "message_count": len(cleaned),
        "raw_message_count": summary.messages,
        "duration_s": cleaned.duration_s,
        "sent": [],
        "messages": [[round(offset, 4), list(message.bytes())]
                     for message, offset in cleaned.events],
    }

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2) + "\n")
    print(f"wrote {out_path} — {summary.kept:,} of {summary.messages:,} "
          f"kept ({removed:,} removed)")
    return 0


# ── Entry ─────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = parser.add_subparsers(dest="command", required=True)

    listing = subs.add_parser("list", help="captures under tests/fixtures/looper/")
    listing.set_defaults(func=cmd_list)

    summary = subs.add_parser("summary", help="onsets, channels, types, "
                              "what strip_forbidden would remove")
    summary.add_argument("capture", metavar="FILE",
                         help="a path, or a bare fixture name")
    summary.set_defaults(func=cmd_summary)

    read = subs.add_parser("read", help="decode and print, like ring.py read")
    read.add_argument("capture", metavar="FILE")
    read.add_argument("--tail", type=int, default=60,
                      help="how many rows to print (default 60)")
    read.add_argument("--all", action="store_true",
                      help="print every matching row, ignoring --tail")
    read.add_argument("--channel", type=int, default=None,
                      help="1-based wire channel to filter on")
    read.add_argument("--grep", default=None,
                      help="substring of the decoded line, case-insensitive")
    read.add_argument("--stripped", action="store_true",
                      help="only what strip_forbidden would remove")
    read.add_argument("--kept", action="store_true",
                      help="only what strip_forbidden would keep")
    read.set_defaults(func=cmd_read)

    clean = subs.add_parser("clean", help="write the stripped take to a "
                            "NEW file — never the input, never tests/fixtures/")
    clean.add_argument("capture", metavar="FILE")
    clean.add_argument("--out", required=True, help="path to write")
    clean.add_argument("--port", default=None,
                       help="port label, if the capture does not carry one")
    clean.add_argument("--force", action="store_true",
                       help="overwrite --out if it already exists")
    clean.set_defaults(func=cmd_clean)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
