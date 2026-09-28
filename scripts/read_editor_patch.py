#!/usr/bin/env python3
"""Read the Haken Editor's Max/MSP patches as evidence about the wire protocol.

WHY THIS EXISTS. `ref/Haken Editor 1052/` is the official editor for the
EaganMatrix — the sound engine the Osmose licenses. Its `.maxpat` files are
JSON, so what the editor SENDS is readable rather than inferred. Every claim in
`docs/HAKEN_EDITOR_EVIDENCE.md` was produced by this script and cites the
subpatch it came from.

READ ONLY. This script never writes to `ref/` and never opens a MIDI port.

Usage:
    # every object and connection in one subpatcher, as a dataflow listing
    read_editor_patch.py show "HE Matrix.maxpat" obj-8
    read_editor_patch.py show "HE MatrixPlotter.maxpat" obj-4

    # who feeds a named send, across every patch in the tree
    read_editor_patch.py feeders "s txMatCfg"
    read_editor_patch.py feeders "s ctlout"

    # every "append <cc> 16" in the tree: the ch16 CCs the editor transmits
    read_editor_patch.py sends

Paths are resolved under REF (below) unless absolute.

A note on reading Max, because two rules decide most of what is claimed:
  * OUTLETS FIRE RIGHT TO LEFT. `t 49 i i` emits outlet 2 first. `buddy 3`
    emits outlet 2, then 1, then 0. That is what fixes message ORDER, and
    getting it backwards inverts every sequence below.
  * `append X Y` turns a value V into the list `V X Y`, and `s ctlout` is the
    editor's own transmit bus taking `value cc channel` (its own comment says
    so, `_Haken_Editor_.maxpat` obj-22 obj-24). So `append 44 16` is
    "ch16 cc44 = V".
"""

import json
import pathlib
import sys


def _find_ref() -> pathlib.Path:
    """`ref/` is gitignored, so it exists only in the MAIN working tree.

    A worktree under `.worktrees/` has no copy of it and never will, so resolving
    against this file's own repo root fails there — silently, if the caller only
    checks that a path exists. Walk up instead, and honour an override.
    """
    import os
    override = os.environ.get("HAKEN_EDITOR_REF")
    if override:
        return pathlib.Path(override)
    for base in pathlib.Path(__file__).resolve().parents:
        candidate = base / "ref" / "Haken Editor 1052"
        if candidate.is_dir():
            return candidate
    raise SystemExit(
        "cannot find 'ref/Haken Editor 1052'. It is gitignored, so it lives in "
        "the main working tree only; set HAKEN_EDITOR_REF to point at it.")


REF = _find_ref()
COMPONENTS = REF / "HE" / "Data" / "components"


def load(name: str) -> dict:
    p = pathlib.Path(name)
    if not p.is_absolute():
        for base in (COMPONENTS, REF, REF / "HE"):
            if (base / name).exists():
                p = base / name
                break
    with open(p, encoding="utf-8", errors="replace") as fh:
        d = json.load(fh)
    return d.get("patcher", d)


def descend(patcher: dict, path: str) -> dict:
    """Follow a slash-separated chain of box ids into nested subpatchers."""
    for step in [s for s in path.split("/") if s]:
        for b in patcher.get("boxes", []):
            box = b.get("box", {})
            if box.get("id") == step and "patcher" in box:
                patcher = box["patcher"]
                break
        else:
            raise SystemExit(f"no subpatcher {step!r} here")
    return patcher


def walk(patcher: dict, path: str = ""):
    """Yield (path, patcher) for this patcher and every subpatcher below it."""
    yield path, patcher
    for b in patcher.get("boxes", []):
        box = b.get("box", {})
        if "patcher" in box:
            yield from walk(box["patcher"], f"{path}/{box.get('id')}")


def label(boxes: dict, box_id) -> str:
    box = boxes.get(box_id, {})
    text = (box.get("text") or "").replace("\n", " ⏎ ")
    cls = box.get("maxclass", "?")
    if cls == "message":
        text = f"msg[{text}]"
    elif cls == "comment":
        text = f"// {text}"
    elif "patcher" in box:
        text += " {subpatcher}"
    if box.get("items"):
        text += f"  items={box['items']}"
    return f"{box_id}<{cls}> {text}"


def cmd_show(name: str, path: str = "") -> None:
    patcher = descend(load(name), path)
    boxes = {b["box"].get("id"): b["box"] for b in patcher.get("boxes", [])}
    edges: dict = {}
    for line in patcher.get("lines", []):
        pl = line["patchline"]
        edges.setdefault(tuple(pl["source"]), []).append(tuple(pl["destination"]))

    def order(i):
        tail = str(i).rsplit("-", 1)[-1]
        return int(tail) if tail.isdigit() else 0

    for box_id in sorted(boxes, key=order):
        print(label(boxes, box_id))
        for (src, outlet), dests in sorted(edges.items()):
            if src != box_id:
                continue
            for dest, inlet in dests:
                print(f"    out{outlet} -> in{inlet} of {label(boxes, dest)}")


def cmd_feeders(target: str) -> None:
    """Every box wired directly into a `send`/`s` object of this name."""
    for f in sorted(REF.rglob("*.maxpat")):
        try:
            root = load(str(f))
        except json.JSONDecodeError:
            continue
        for path, patcher in walk(root):
            boxes = {b["box"].get("id"): b["box"] for b in patcher.get("boxes", [])}
            sinks = {i for i, b in boxes.items()
                     if (b.get("text") or "").strip() == target}
            if not sinks:
                continue
            srcs = {line["patchline"]["source"][0]
                    for line in patcher.get("lines", [])
                    if line["patchline"]["destination"][0] in sinks}
            for s in sorted(srcs):
                box = boxes.get(s, {})
                text = (box.get("text") or "").replace("\n", " ")
                print(f"{f.relative_to(REF)}{path}\t{s}\t{box.get('maxclass')}\t{text!r}")


def cmd_sends() -> None:
    """Every `append <cc> 16` — the channel-16 CCs the editor transmits."""
    hits: dict[str, list[str]] = {}
    for f in sorted(REF.rglob("*.maxpat")):
        try:
            root = load(str(f))
        except json.JSONDecodeError:
            continue
        for path, patcher in walk(root):
            for b in patcher.get("boxes", []):
                text = (b.get("box", {}).get("text") or "").strip()
                parts = text.split()
                if len(parts) == 3 and parts[0] == "append" and parts[2] == "16":
                    hits.setdefault(parts[1], []).append(
                        f"{f.relative_to(REF)}{path}")
    for cc in sorted(hits, key=int):
        print(f"ch16 cc{cc}")
        for where in hits[cc]:
            print(f"    {where}")


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        raise SystemExit(__doc__)
    cmd, args = argv[1], argv[2:]
    if cmd == "show":
        cmd_show(*args)
    elif cmd == "feeders":
        cmd_feeders(*args)
    elif cmd == "sends":
        cmd_sends()
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv)
