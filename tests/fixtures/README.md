# tests/fixtures — what is in here, and where each file came from

Two kinds of file, and the difference is the whole point of this README:
**generated** captures composed by this project's own encoders, and
**recorded** captures of the owner's own hands on the owner's own
instrument. Nothing here is a factory preset. Until 2026-09-28 the suite
ran on captures of Expressive E's factory presets taken off the wire; those
are the vendors' content and left the tree for a private data repository
(`git log --diff-filter=D --name-only -- tests/fixtures` finds them).

## Generated — `scripts/gen_test_fixtures.py`

Written by the generator from a seed, checked by `tests/test_gen_test_fixtures.py`
(`--check`: a committed file that no longer equals its regeneration fails the
suite). `synthetic-spec.json` holds every invented value by name, and
`tests/synthetic.py` is how a test reads it.

| file | what it is |
|---|---|
| `config-dump-alpha.json` | one solicited configuration of the preset `alpha` — a 25-point subtractive patch — with the recorded gesture below interleaved through it, as the original capture had a finger through its dump |
| `config-dump-alpha-announcement.json` | `alpha`'s ~30-message announcement: name, tags, DSP load, program change |
| `config-dump-beta-formulas.json` | `beta`, with its stream-19 formula block (formula A, 79 ids) |
| `config-dump-full-alpha.json`, `config-dump-full-beta.json` | deep captures: the configuration, then every formula the patch names, each with the device's answering re-dump |
| `decoded-alpha.json` | `decode()` of `config-dump-alpha.json`'s collector window on the day it was generated — the frozen answer `test_collector.py` compares against |
| `corpus/*.json` | four timestamped sessions in the shape the instrument was measured to use: a recall's double burst, a poll/recall collision, a four-slot scan segment, a front-panel change. `tests/corpus.py` reads them |
| `library-synthetic.json` | a 640-slot library: 609 placed rows in two alphabetised runs, 31 empty slots, 61 addressless twins (five of them disagreeing with their row) |
| `synthetic-spec.json` | the contract: every value the generator invented |

The STRUCTURE of every generated file is the instrument's — which streams,
in which order, how many ids, which CCs, where the identity sits, what a
recall's answer carries that a solicited one does not — read off real
captures and pinned by the conversation tests. The VALUES are invented.

## Recorded — the owner's own playing

| file | what it is |
|---|---|
| `gesture-key-release-haken.json` | 324 channel-2 messages: one key, already down, releasing — `ccFracXYZ` then Y, bend and channel pressure, `note_off`, pressure to nothing. Lifted out of the capture that carried it; the only evidence this project holds about a note's release |
| `keyboard/keyboard-<mode>-<port>.json` | four performances, the same hands in two modes on two ports. `tests/corpus.py`'s `performances()`; the names state the PORT because velocity is a property of the port |
| `looper/` | two takes for the looper, and its own README |
| `sample-sparkline.gif` | a picture, for a rendering test |

Nothing in this directory is transmitted to an instrument by the suite.
