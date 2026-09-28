################################################################################
# verify_archive_ids.py — the measurement that `ARCHIVE_CH15` rests on.
#
# PURPOSE
#   `scripts/archive.py` unpacks the vendor archive's channel-15
#   configuration bytes into real 10.52 `s_Mat_Poke` ids. That table is not a
#   reading of a document — Haken documents nothing about channel 15 — it is an
#   ALIGNMENT against six presets this project holds in BOTH forms:
#
#       fat model d        tests/fixtures/config-dump-fat-model-d.json
#       alenvers           tests/fixtures/corpus/  (bank 30 program 7)
#       algo call          tests/fixtures/corpus/scan-segment-b30p07-p10.json
#       altersaw                    "                       (30:09)
#       ambiant analog 1            "                       (30:10)
#       anatolianpad       tests/fixtures/corpus/front-panel-change.json
#
#   A wire dump states all 72 stream-20 ids every time and an archive states
#   only what differs from default, so for every id the comparison is
#   "archive value, or 0 if absent" against "what the device says it holds".
#   156 comparisons, and the table is only worth anything while every one of
#   them holds.
#
#   THIS EXISTS BECAUSE THE PROJECT HAS PAID FOR THE ALTERNATIVE. The reading
#   this replaces — "the archives use 7.x-era id numbering" — was reasoning
#   over the same files with no wire dump beside them, and it propagated into
#   two documents, a script header and a trap in CLAUDE.md before anybody
#   checked it against an instrument that had already answered.
#
# USAGE
#   python3 scripts/verify_archive_ids.py          # 156 comparisons
#   python3 scripts/verify_archive_ids.py -v       # ...id by id
#
#   Exits non-zero on the first disagreement. NO HARDWARE, NO NETWORK — it
#   reads `ref/` and `tests/fixtures/`, and writes nothing anywhere.
#
#   `ref/` is gitignored so it lives in the MAIN checkout; the path is found by
#   walking up from this file, or set HAKEN_EDITOR_REF.
################################################################################

import json
import os
import sys
from pathlib import Path

import mido

#: Where the vendor captures live now — `OSMOSE_DATA`, or the sibling checkout.
DATA = Path(os.environ.get("OSMOSE_DATA", str(Path(__file__).resolve().parents[2] / "osmose-data")))
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from archive import ARCHIVE_CH15, read  # noqa: E402

from osmose.wire import matrix_names  # noqa: E402
from osmose.wire.dump import decode  # noqa: E402

_TAIL = Path("ref") / "Haken Editor 1052" / "HE" / "Firmware" / "SysPresets" / "Osmose"


def corpus_dir() -> Path:
    override = os.environ.get("HAKEN_EDITOR_REF")
    if override:
        return Path(override) / "HE" / "Firmware" / "SysPresets" / "Osmose"
    for base in (REPO, *REPO.parents):
        if (base / _TAIL).is_dir():
            return base / _TAIL
    raise SystemExit("cannot find the SysPresets/Osmose corpus; set HAKEN_EDITOR_REF")


def wire_dumps() -> dict[str, dict[int, int]]:
    """Every preset this repository holds a COMPLETE configuration dump of.

    Keyed by name, because that is the only thing an archive and a dump have
    in common — an archive has no `s_Name` stream and the filename is the name.
    A dump with fewer than 72 matrix ids is an announcement and says nothing
    about the configuration.

    **TWO DUMPS THAT NAME THE SAME PRESET CAN DISAGREE, and taking whichever
    one comes first is how this script failed on its first run.** The corpus
    holds FOUR complete dumps calling themselves `alenvers`. Three are
    identical. The fourth is `poll-recall-collision` burst 0 — the 810-message
    capture that fixture exists to demonstrate, where the idle poll's dump and
    the recall's dump ran together — and it carries `idMiddleC` 72 and
    `idReciType` 6 where the other three say 60 and 1, which is somebody
    else's preset showing through. Iterating `scenarios()` in one order picked
    the three, in another the one.

    So a name with several dumps is settled by MAJORITY, the outlier is named
    on stdout, and a name with no majority is dropped rather than guessed at.
    CLAUDE.md's *"a dump answers the question that was asked before it
    started"* is the mechanism; this is what it looks like from downstream.
    """
    sys.path.insert(0, str(REPO / "tests"))
    from tests.corpus import bursts, scenarios

    claims: dict[str, list[tuple[str, int, dict[int, int]]]] = {}
    for scenario in scenarios():
        for burst in bursts(scenario):
            if len(burst.dump.matrix) == 72 and burst.dump.preset_name:
                claims.setdefault(burst.dump.preset_name, []).append(
                    (scenario, burst.index, burst.dump.matrix))

    # The hardware capture of `fat model d` left the tree 2026-09-28 for the
    # private osmose-data repository (vendor data; git history has it).
    committed = DATA / "fixtures" / "config-dump-fat-model-d.json"
    if committed.exists():
        dump = decode([mido.Message.from_bytes(m) for m in json.loads(committed.read_text())])
        claims.setdefault(dump.preset_name or "fat model d", []).append(
            ("config-dump-fat-model-d.json", 0, dump.matrix))

    out: dict[str, dict[int, int]] = {}
    for name, seen in claims.items():
        tally: list[tuple[dict[int, int], list[str]]] = []
        for scenario, index, matrix in seen:
            for candidate, backers in tally:
                if candidate == matrix:
                    backers.append(f"{scenario}#{index}")
                    break
            else:
                tally.append((matrix, [f"{scenario}#{index}"]))
        tally.sort(key=lambda pair: len(pair[1]), reverse=True)
        if len(tally) == 1:
            out[name] = tally[0][0]
            continue
        if len(tally[0][1]) == len(tally[1][1]):
            print(f"  DROPPED {name}: {len(tally)} dumps disagree with no "
                  f"majority — {[b for _, b in tally]}")
            continue
        losers = [b for _, backers in tally[1:] for b in backers]
        print(f"  {name}: {len(tally[0][1])} dumps agree, ignoring {losers} "
              f"— a capture that answers for another preset")
        out[name] = tally[0][0]
    return out


def main(argv: list[str]) -> int:
    verbose = "-v" in argv
    corpus = corpus_dir()
    pairs = wire_dumps()

    # Only the ids the unpacking actually writes. Everything else in a dump
    # either has no archive representation at all or comes off channel 16.
    touched = sorted({pid for fields in ARCHIVE_CH15.values()
                      for pid, _, _ in fields})

    agree = 0
    faults: list[str] = []
    checked: list[str] = []
    for name in sorted(pairs):
        path = corpus / f"{name}.mid"
        if not path.exists():
            continue                     # an Expressive E addition, not Haken's
        archive, _ = read(path)
        checked.append(name)
        for pid in touched:
            # Absent from an archive means "at its default", which every one of
            # these ids has as 0 — see the six presets, where the device reports
            # 0 for every id the archive omits.
            got, want = archive.matrix.get(pid, 0), pairs[name][pid]
            if got == want:
                agree += 1
                if verbose:
                    print(f"    ok  {pid:3d} {matrix_names.matrix_name(pid):<14} {got}")
            else:
                faults.append(f"{name}: id {pid} "
                              f"({matrix_names.matrix_name(pid)}) "
                              f"archive says {got}, the device says {want}")
        print(f"{name:<20} {'OK' if not faults else 'see below'}")

    print()
    print(f"{len(checked)} presets held in both forms, {len(touched)} ids each")
    print(f"{agree} comparisons agree, {len(faults)} disagree")
    if not checked:
        print("NOTHING WAS COMPARED — no wire dump matched a vendor archive by "
              "name. That is a pass by vacuum and must not read as one.")
        return 2
    for fault in faults:
        print("  FAULT:", fault)
    return 1 if faults else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
