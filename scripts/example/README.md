# `scripts/example/` — one worked block dataflow diagram

`elk_blocks_example.py` is the smallest complete version of the diagram
`scripts/gen_preset_blocks.py` renders for every preset in the library
(`docs/presets/blocks/*.html`, e.g. `30-030-bansuri.html`): a directed graph
laid out by **ELK** as a **layered (Sugiyama) graph**, left to right, with
**orthogonal** edge routing and rounded corners, boxes gathered into regions,
and every line starting and stopping on a named socket.

Six invented boxes — a toy synth voice. **No instrument, no database, no
network**, so it can be read start to finish as the answer to *"how do I draw
one of these?"*.

```bash
python3 scripts/example/elk_blocks_example.py            # writes elk-blocks-example.html
python3 scripts/example/elk_blocks_example.py --open     # ...and opens it
python3 scripts/example/elk_blocks_example.py -o /tmp/x.html
```

Needs **node 18+** on PATH (`brew install node` / `apt install nodejs`).
elkjs itself is vendored under `scripts/vendor/`, so nothing is
fetched. Exit status is non-zero if the layout invariant is violated.

## The five steps, and which file each one lives in

| | | |
|---|---|---|
| 1 | measure the boxes ourselves | `blocks_draw.text_width()` — ELK cannot measure text, and under-measuring spills words over the wires |
| 2 | describe the graph | this file — nodes, regions, `FIXED_POS` ports at the exact socket rows step 5 draws |
| 3 | lay it out | `elk_bridge.run_elk()` → `vendor/elk_layout.mjs` → vendored elkjs |
| 4 | **check the invariant** | `elk_bridge.overlaps()` — no edge geometry inside a box it is not attached to |
| 5 | draw what was measured | this file, at the coordinates ELK answered with |

Step 4 is the whole reason this project left graphviz: `splines=ortho`
silently discarded every port, and 26 of 71 edges crossed a box interior with
no spline mode fixing it. `tests/test_gen_preset_blocks.py` asserts the same
invariant across all 609 presets.

## Sharing it

`make_zip.sh` builds a standalone bundle — the demo plus the two modules it
borrows plus `vendor/`, all stdlib Python and node, nothing else:

```bash
scripts/example/make_zip.sh [DEST.zip]
```

**The bundle carries elkjs, which is EPL-2.0 / GPL-3.0-or-later**, so
`vendor/LICENSE-EPL-2.0.md` and `vendor/README.md` (the version pin, the
tarball, the sha256) go with it — that is what the EPL arm asks for, and the
file is shipped unmodified. Everything else in the bundle is this project's
own code.
