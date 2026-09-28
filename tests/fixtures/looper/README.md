# A real live-playing capture, for the looper/sequencer prototype

`keyboard-mpe-globalbend-haken.json` / `keyboard-mpe-globalbend-play.json` —
one performance, 141 seconds, both ports, taken 2026-08-05 while this
prototype was being built: MPE notes plus movement on the global bend and
mod controls, played live against the real instrument specifically so the
looper's first rung would have real material beyond
`tests/fixtures/keyboard/keyboard-mpe-*.json`.

**Deliberately kept OUT of `tests/fixtures/keyboard/`.** That directory is a
curated 2×2 (mode × port) comparison — `tests/test_keyboard.py`'s own header:
"two ports x two `External MIDI Mode` settings, taken minutes apart by the
same hands. That crossing is the whole point" — and its `MEASURED` table and
`test_the_performances_are_readable_and_say_what_they_are` assert the
directory's contents by exact name. Dropping an unrelated fifth/sixth capture
in there would break that assertion and blur a controlled comparison this
project already went to some trouble to keep clean, for a capture that isn't
part of the same experiment. `corpus.performances()` globs non-recursively,
so this subdirectory is invisible to it and to every test built on top of it
— on purpose.

**Provenance, in full, is in each file's own `notes` field** (`corpus_json`'s
convention: state what a capture is and is not). In short: extracted from a
full-session `wire dump midi` ring dump taken over the control socket
(TCP, `synthpi.local:5510`), windowed by hand to the ~141s that was actual
playing (`scripts/ring.py`'s own `events_of`/`corpus_json` did the
real work — this was NOT hand-encoded). The rest of that session's ring
(recall tests, `midi.send` probing, idle traffic) is not represented here.

Same on-disk shape as every other capture in this repository
(`scenario`, `captured`, `port`, `notes`, `message_count`, `duration_s`,
`sent`, `messages` — `[t, [status, d1, d2]]` pairs, seconds since the window
opened) — `tests/corpus.py`'s `load()` reads it by name if this directory is
ever pointed at from a test, and `Keyboard.feed()` can be driven off
`messages` directly exactly as `tests/test_keyboard.py` already does for the
curated set.

**What makes it worth having, specifically**: channel-1 traffic (CC 12–26,
67–68, 90–97 — front-panel macros and other master-channel movement) appears
*during* the performance, interleaved with real member-channel note/bend/
pressure data on channels 2–13. `docs/superpowers/specs/
2026-08-05-looper-sequencer-design.md` §8 names exactly this as a
falsification case for its own design: *"If a captured take shows channel-1
macro traffic during a performance... the residual-bytes channel... becomes
load-bearing on day one rather than an edge case."* This capture is the
first evidence either way.
