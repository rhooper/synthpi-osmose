# `scripts/vendor/` — third-party code, verbatim

This is the only vendored third party in this repository. Everything here is
committed as it was published, and **`elk.bundled.js` is never edited** — see
*Licence* below for why that matters, and *Changing behaviour* for where a
change goes instead.

## What is here

| file | what it is |
|---|---|
| `elk.bundled.js` | [elkjs](https://github.com/kieler/elkjs) 0.12.0, the UMD build |
| `LICENSE-EPL-2.0.md` | that package's own `LICENSE.md`, verbatim |
| `elk_layout.mjs` | **ours** — the stdin/stdout bridge Python calls |

## Pin

```
package        elkjs@0.12.0
tarball        https://registry.npmjs.org/elkjs/-/elkjs-0.12.0.tgz
npm integrity  sha512-YZcKynxVxYoKIOEpywEPwCFdg+BTbxQRNf3pbwdDCvc8O3kQD8bmIwSxKU1eOTVc4Xo+VG9Te+575mlfvOrhEQ==
elk.bundled.js 1,609,707 bytes
sha256         1222e44f953ce7746af23801e723708f8e6f436b8b377a6a5fc7552f34a307b3
```

`tests/test_elk_bridge.py` asserts that sha256 on every run (`ELK_SHA256`). It is a
supply-chain pin **and** the enforcement of "never edited" — see *Licence*.

To re-pin at a new version:

```bash
npm pack elkjs@<version>
tar xzf elkjs-<version>.tgz
cp package/lib/elk.bundled.js  scripts/vendor/elk.bundled.js
cp package/LICENSE.md          scripts/vendor/LICENSE-EPL-2.0.md
shasum -a 256 scripts/vendor/elk.bundled.js   # update this file AND the test
```

Then re-run the layout invariant and the option-sensitivity test before
trusting it: ELK ignores an option id it does not know **and** an unparseable
value on one it does, silently, so a version bump can quietly stop honouring
half the layout.

## Why the bundle and not the split build

elkjs also ships `elk-api.js` + `elk-worker.min.js`, meant to be driven
through a `Worker`. Together they are 1,605,116 bytes — **4,591 bytes smaller
than the bundle, 0.3%** — and cost a `Worker` shim under node plus a second
file to keep in step. The bundle is UMD, so `require()` reaches it directly.
Not worth 0.3%.

`elk-worker.js` (unminified, 4.6 MB) is deliberately **not** here.

## Licence

elkjs is dual-licensed: **`EPL-2.0 OR GPL-3.0-or-later`**. This project takes
the EPL-2.0 arm, and `LICENSE-EPL-2.0.md` beside it is that licence's text.

EPL-2.0 is *file-level* weak copyleft. Shipping this file **unmodified**,
with its licence text and a statement of where it came from — which is what
this README is — satisfies it, and it reaches nothing else in this tree.
`gen_preset_blocks.py`, `elk_layout.mjs` and everything under `osmose/` are
unaffected.

**The moment `elk.bundled.js` is edited, that stops being true**: EPL-2.0's
source-availability obligation would attach to the modification, and this
project would owe the modified source. The sha256 test is what makes an
accidental edit loud rather than silent.

Note this is a *separate* question from the one CLAUDE.md records as open
under *Open and blocked* — `HakenMidi.h`'s licence, which carries a bare
copyright notice with no grant at all. That one is unresolved and blocks any
public release. This one is resolved: elkjs is explicitly ours to
redistribute, under a licence whose terms are in the file next to it. Keep
the two apart when the release question is next asked.

## Changing behaviour

Everything this project needs from ELK is reachable through layout options
and the graph it is handed. If something needs to change, it changes in
`elk_layout.mjs` or in the graph `gen_preset_blocks.py` builds — never in the
vendored file.

## Why ELK at all

`gen_preset_blocks.py` used graphviz `dot` at `splines=ortho` until
2026-08-12. Measured on `presets/30-000.json` before the change:

- **`splines=ortho` silently discards ports.** The source said
  `touch:x:e -> OscFil1:in13:w`; the SVG graphviz emitted read
  `touch:e -> OscFil1:w`.
- **26 of 71 edges crossed a box interior**, and no spline mode fixed it —
  `spline` 16/71, `polyline` 14/71, `curved` 17/71 — because the cause was
  node placement, not the router.
- Graphviz has **no rounded-corner option for orthogonal edges**.

ELK's layered algorithm reserves routing lanes between layers, so an
orthogonal edge cannot cross a box; ports pin to an exact position; and the
corner radius is ours because we emit the SVG ourselves.

## `git` hygiene

`.gitattributes` marks `elk.bundled.js` `linguist-vendored -diff`, so
`git diff` never prints 1.6 MB of minified GWT. `tests/test_lint.py` only
walks `*.py`, so ruff never sees it.
