# Traps — logging, linting, the appliance

Everything here cost real time to find. It was one list in `CLAUDE.md`
until 2026-08-04, when that file reached 3,960 lines; the RULE for each
of these still lives there, one to three lines with a pointer to the
heading below. **This file is the evidence** — what was measured, when,
against which firmware, and what the measurement does not cover.

24 traps. `CLAUDE.md` § Traps is the index.

---

## Logging

### logging.StreamHandler resolves sys.stderr ONCE, when constructed

- **`logging.StreamHandler` resolves `sys.stderr` ONCE, when constructed.**
  pytest's capsys swaps the stream afterwards, so every test asserting on what
  the app said would capture nothing and pass for the wrong reason — and
  `osmose/qt/reload.py` re-execs the process, which a held stream does not survive.
  `log._StderrHandler` looks it up per record; `tests/test_log.py` fails if it
  stops doing so.

### propagate is off on the osmose logger

- **`propagate` is off on the `osmose` logger.** Alembic configures the root
  logger when run from a shell, and a propagating record prints twice.

### logger() configures on first use. Deliberate

- `logger()` configures on first use. Deliberate — this is an application, not a
  library, and the alternative is an entry point that silently says nothing.

### STDERR IS NOT THE ONLY CHANNEL ANY MORE

- **STDERR IS NOT THE ONLY CHANNEL ANY MORE — THE RING IS THE ONE THE PANEL
  CAN SHOW.** `osmose/log.py` keeps the most recent `RING_LINES` = 1,000 lines
  beside the stderr handler (same records, same tree, ~300–400 KB worst case),
  `models/eventlog.py` drains it ON THE TICK — records land from off the GUI
  thread, rtmidi's and a dying worker's, and a Qt model must never be pushed
  into from there — and the INFO view's LOG pane and the header's `FAULT`
  flash both read that model. Newest RECORD first, not newest line: a
  traceback is several lines of one `rec`, and reversing those too prints it
  feet-first. A fault is ERROR+ or a record marked `extra={"fault": True}`; a
  plain WARNING is an operational condition and deliberately does not flash.

### QML ERRORS DO NOT GO THROUGH PYTHON LOGGING

- **QML ERRORS DO NOT GO THROUGH PYTHON LOGGING, and the bridge that routes
  them MUST NOT be installed by `build_shell`.** A throwing binding is a
  message to Qt's own handler — `qInstallMessageHandler`, which is
  last-writer-wins — and `qtlog.install()` is what turns it into a MARKED
  fault record (this is where RESTORE's TypeError would have appeared).
  `main()` and `render_ui.py` install it; `tests/surface.py` installs its
  `_Watch` capture around the shell, so a bridge inside `build_shell` would
  silently displace it and every "no QML complaints" assertion in the suite
  would hold vacuously — a gate defeated by the thing it gates. The BENIGN
  fontconfig line is demoted to info, or the panel would flash FAULT at every
  cold boot and teach the flash to be ignored.

### WHAT THE FAULT ROUTES COVER, exactly

- **WHAT THE FAULT ROUTES COVER, exactly.** Qt messages (including every QML
  warning/error); uncaught Python exceptions via `sys.excepthook` — which on
  this stack includes exceptions in Python SLOTS invoked from Qt, because
  PySide reports them through `PyErr_Print` and that calls the hook, measured
  and pinned by `tests/test_faults.py` — and thread deaths via
  `threading.excepthook`. NOT covered: exceptions somebody's `except`
  swallowed, `sys.unraisablehook` cases (a throwing `__del__`), and anything
  fatal at the C++ level. A `qFatal` is logged before Qt aborts, so it reaches
  stderr and not the panel. `KeyboardInterrupt` goes to the default hook: a ^C
  is a request, not a fault.

### THE FLASH RIDES THE TICK, NOT A QML TIMER

- **THE FLASH RIDES THE TICK, NOT A QML TIMER.** `FLASH_S` = 4 s is armed and
  expired by `Log.poll`, and the fades are `Theme.easeExternal`-fed — which is
  what keeps `test_a_frozen_surface_has_NOTHING_still_moving_in_it` clean.
  The flash takes the activity lane's SLOT (one slot is that lane's whole
  design), says a COUNT because the lane's ~152px ceiling would elide any
  message into noise, and tapping it opens the log itself — OPEN FIRST, AIM
  SECOND, because `detailOpen`'s setter resets `detailView` on open. The
  press sweep cannot reach it (invisible unless a fault is flashing — the
  activity-lane trap again), so `test_header.py` presses it by name.

---

## Linting

### RUFF'S DEFAULT RULE SET IS NOT THE ONE ITS DOCUMENTATION DESCRIBES

- **RUFF'S DEFAULT RULE SET IS NOT THE ONE ITS DOCUMENTATION DESCRIBES, and
  the difference is 400 rules.** Measured on **0.16.1**, `ruff check
  --isolated` enables **413** rules where the docs still call the default
  `E4`, `E7`, `E9`, `F`. That is the whole reason the `dev` extra pins
  `ruff>=0.16,<0.17`: this project's `ignore` list was reasoned against the
  findings that broad default produced, so an unpinned ruff is a different
  linter from one install to the next and `test_lint.py` would fail on
  somebody else's machine for nothing anybody changed. **Read
  `ruff check --show-settings` before believing anything about which rules
  are on**, and note the general form — a tool whose default moves is a tool
  whose "clean" means something different every release.

### A BARE ruff --fix ON THIS TREE WOULD HAVE DELETED 149 # noqa COMMENTS

- **A BARE `ruff --fix` ON THIS TREE WOULD HAVE DELETED 149 `# noqa`
  COMMENTS.** They read as `RUF100 unused-noqa` because the rule they name —
  `E402` — is not in that 413-rule default, and ruff's fix for an unused
  suppression is to remove it. It is the `archive.py` shape again: the tool
  is not wrong about what it can see, and what it can see is not the
  question. The config enables `E4`/`E7`/`E9` so the suppressions mean
  something. **Never a bare `--fix`. `--diff --fixable RULE` first, one rule
  at a time**, which is how two fixes in this tree were caught being wrong
  (SIM905 flattening a 128-name vendor table onto one 2,000-character line,
  SIM114 merging two `elif` arms whose bodies agree and whose meanings do
  not).

- **...and `ruff check --select RUF100` ANSWERS A DIFFERENT QUESTION FROM THE
  ONE YOU ASKED — 159 findings, every one a lie.** RUF100 judges a `# noqa`
  against the **currently enabled** rules, so narrowing the selection to
  inspect one rule turns every suppression for every OTHER rule into an
  unused one. The obvious diagnostic command and the obvious fix command are
  the same command with `--fix` on the end, and it strips the tree. **Ask
  RUF100 only as part of the whole configuration.** The general shape is the
  `--isolated` one from the other direction: a rule whose verdict depends on
  the rest of the selection cannot be measured in isolation, and nothing in
  the output says so.

### E402 PERMITS A CALL BEFORE AN IMPORT AND REFUSES AN ASSIGNMENT

- **E402 PERMITS A CALL BEFORE AN IMPORT AND REFUSES AN ASSIGNMENT, which is
  what decides whether a suppression here is real.** Measured, four one-file
  probes on 0.16.1:

  ```
  sys.path.insert(0, str(Path(__file__).parent))  then import   NO E402
  os.environ.setdefault("A", "b")                 then import   NO E402
  ROOT = Path(...).parents[2]; sys.path.insert(...) then import    E402
  X = 1                                           then import    E402
  ```

  So `tests/surface.py`, `tests/test_qt_app.py` and the archive scripts —
  which only ever CALL — needed no suppression and carried forty-four
  between them; every script that names its root first genuinely does. **One
  added assignment puts eleven of `surface.py`'s import lines in the red**,
  and the answer then is to restore the suppression rather than to move the
  imports: the platform plugin has to be chosen before Qt is loaded.

- **...and A `# noqa:` WRITTEN INSIDE PROSE IS PARSED AS A DIRECTIVE.** The
  comment explaining the entry above originally spelled the code out and ruff
  answered `warning: Invalid # noqa directive on tests/surface.py:34`. It is
  a warning rather than an error, so it lands in the output above the
  findings and is easy to scroll past. Describe the suppression; do not
  quote it.

### IMPORT SORTING WOULD HAVE DEMOTED render_ui.py's REGISTRY IMPORT AND LEFT THE…

- **IMPORT SORTING WOULD HAVE DEMOTED `render_ui.py`'s REGISTRY IMPORT AND
  LEFT THE PARAGRAPH SAYING IT WAS FIRST.** `from osmose.qt import registry`
  sits above six `osmose.core.*` imports under a comment beginning "BEFORE
  ANY QQmlEngine IS BUILT, AND THAT IS THE ONLY REASON IT IS UP HERE".
  Alphabetically `osmose.qt` goes below `osmose.core` and `osmose.params`,
  and the comment travels with the import — so `I001 --fix` produces a file
  that still says "it is up here" about a line that is now sixth. Nothing
  under `osmose.core` builds an engine today, so it breaks nothing on the day
  it happens and removes the record of why it must not happen later.
  `# isort: split` ends the section there. **Before applying a sort, read
  what the comments in the block CLAIM about the order.**

### ruff format IS NOT RUN AND MUST NOT BE

- **`ruff format` IS NOT RUN AND MUST NOT BE.** This tree hand-aligns tables
  of constants, comment rules and prose blocks, and several measurements in
  this file cite a line. There is no formatter here and the absence is a
  decision.

### THERE IS NO target-version, DELIBERATELY

- **THERE IS NO `target-version`, DELIBERATELY.** Ruff reads it from
  `requires-python`, which is `>=3.14` for a load-bearing reason of its own
  (PEP 649, and an unquoted forward reference in `osmose/store/presets.py`).
  Two homes for one number is the shape `Modal.inset` exists to avoid — and a
  `target-version` that drifted below the floor would quietly stop ruff
  offering the 3.14-only rewrites the floor was raised to allow.

### A RULE IGNORED IN THE CONFIG IS A RULE NOBODY ARGUES WITH AGAIN

- **A RULE IGNORED IN THE CONFIG IS A RULE NOBODY ARGUES WITH AGAIN.**
  `BLE001` and `S110` were in the first draft's `ignore` list on the grounds
  that the panel is the whole X session and an unhandled exception is a black
  screen. True — and an argument about twenty SITES, not about a rule. Seven
  of them already carried a hand-written `# noqa: BLE001`, which is the tell
  that somebody had been reasoning site by site all along. They are split now
  by what the file IS: `wire/backend_serial.py` and `wire/backend_usb.py` get
  a per-file entry, because turning an absent device into a return value is
  their entire job and twelve sites is twelve copies of one sentence; the
  other seven say it at the line. **Prefer the narrowest scope that does not
  make you write the same comment twice.**

---

## The appliance

### A Lite image lacks five things a desktop image gave for free

- **A Lite image lacks five things a desktop image gave for free**, and every one
  failed quietly: pip and venv, X and lightdm, a condensed font, Qt 6's eight
  xcb libraries, and **`graphical.target`** — without which lightdm is *enabled
  and never started* and the panel is simply black. All five are in
  `install.sh`.

### PEP 668

- **PEP 668**: Debian 12+ marks the system Python externally managed, so
  `pip install --user` does not warn, it **refuses**.

### git rm -r DOES NOT DELETE A PACKAGE — it deletes the TRACKED files in it

- **`git rm -r` DOES NOT DELETE A PACKAGE — it deletes the TRACKED files in it.**
  `osmose_ui/` survived B7 twice over, on both machines, because everything
  gitignored stayed: `_version.txt` (written by the deploy stamper) and eight
  `__pycache__` directories. `git ls-files | grep osmose_ui` counts **0** and
  the directory is still there. That matters because an ignored `.pyc` with no
  `.py` beside it is an implicit NAMESPACE PACKAGE — `import osmose_ui`
  SUCCEEDS and returns an empty module, so the failure surfaces as an
  `AttributeError` somewhere unrelated rather than as `ModuleNotFoundError`.
  And `_version.txt` is not in `deploy.sh`'s exclude list, so rsync faithfully
  copied the corpse back to the Pi after it had been removed there by hand.
  **`rm -rf` the directory, then check `python3 -c "import osmose_ui"` actually
  fails.**

### A DEPLOY THAT CHANGES session.sh's ARGUMENTS CANNOT BE PICKED UP BY --reload

- **A DEPLOY THAT CHANGES `session.sh`'s ARGUMENTS CANNOT BE PICKED UP BY
  `--reload`, and it does not fail quietly.** The app re-execs ITSELF, with the
  argv `session.sh` computed when the session started — so the new binary runs
  under the old command line. At B7 that meant the freshly deployed app was
  handed `--surface v2`, which it had just stopped accepting: `error:
  unrecognized arguments`, exit 2, and `session.sh`'s restart loop tried again
  immediately. **A blank panel in a tight restart loop, on a deploy whose own
  output said "done".** `sudo systemctl restart lightdm` is the fix and it is
  the ONLY fix — the environment and the command line are both read once per
  session. Anything touching `session.sh`'s argument list needs one in the same
  breath as the deploy.

### session.sh is #!/bin/sh, which on Debian is DASH

- **`session.sh` is `#!/bin/sh`, which on Debian is DASH.** A `[[ ]]` in it
  prints to a log nobody reads and takes the `||` branch. `dash -n` cannot catch
  it — to dash, `[[` is just a command name. `tests/test_deploy_scripts.py` does.

### cmdline.txt must stay ONE LINE

- **`cmdline.txt` must stay ONE LINE.** A stray newline silently drops every
  parameter after it, including `root=`.

### GPIO serial MIDI: dtoverlay=midi-uart0 makes 38400 put exactly 31250 on the…

- GPIO serial MIDI: `dtoverlay=midi-uart0` makes 38400 put exactly 31250 on the
  wire. Always PL011, never the mini-UART.

### If a compositor is ever introduced

- If a compositor is ever introduced, Raspberry Pi OS's `labwc` ships
  `<mouseEmulation>yes</mouseEmulation>`, which collapses every touch into one
  mouse pointer **before any client sees it**.

### /var/run/osmose.ctl CANNOT BE CREATED BY THIS APP

- **`/var/run/osmose.ctl` CANNOT BE CREATED BY THIS APP.** Read off the Pi
  2026-08-05, when the owner asked for the control socket to live there:

  ```
  $ ls -ld /var/run /run
  lrwxrwxrwx 1 root root    4 ... /var/run -> /run
  drwxr-xr-x 26 root root 800 ... /run
  ```

  The app runs as the login user (uid 1000) under lightdm. Binding a socket in a
  root-owned 0755 directory needs root, and the two designs that would have
  worked — a setuid helper, or a sudo rule — are both root privileges acquired
  in order to place a file.

  `install.sh` already does root work at install time, so the whole fix is one
  declarative line (`deploy/pi/osmose-tmpfiles.conf`, installed as
  `/etc/tmpfiles.d/osmose.conf`):

  ```
  d /run/osmose 0700 %OSMOSE_USER% %OSMOSE_USER% -
  ```

  **A `mkdir` in `session.sh` would have worked exactly once.** `/run` is a
  TMPFS: the directory survives until the next power cut and then does not,
  and the failure is silent — `control/paths.resolve_socket` falls through to
  `$XDG_RUNTIME_DIR` or `$TMPDIR` while `osmosectl`, which mirrors the same
  four rules in the same order, is still looking in `/run`.
  `systemd-tmpfiles` recreates it before any session starts, which is the only
  place that guarantee can live.

  **The account is substituted, not hard-coded**, and the installer's verify
  step asks for WRITABILITY rather than existence
  (`sudo -u $APP_USER test -w /run/osmose`). A directory made for the wrong
  user exists perfectly and produces precisely the silent fallback above.

  The socket inside is 0600 — Qt's `QLocalServer::UserAccessOption` — and on a
  single-user appliance that is the whole access control. It is honest:
  anybody who can open that socket could already run the app themselves. The
  TCP listener is the one that needs a token, because it is a real port on a
  real LAN.

### A UNIX SOCKET PATH HAS A HARD 104-BYTE CEILING AND QT CALLS IT `Name error`

- **A UNIX SOCKET PATH HAS A HARD 104-BYTE CEILING AND QT CALLS IT `Name
  error`.** Found 2026-08-05, on the first run of `tests/test_control_server.py`.

  It is not a Qt limit. It is `sun_path` in `struct sockaddr_un` — 104 bytes
  on macOS, 108 on Linux — and Qt's report of one byte over is:

  ```
  QLocalServer::listen: Name error
  ```

  No length, no path, no mention of a limit. It reads like a permissions
  problem, which is where an hour goes.

  Every socket test in the suite failed at once, because pytest's `tmp_path`
  on macOS is around 140 characters:

  ```
  /private/var/folders/95/fhhnd…/T/pytest-of-<user>/pytest-161/popen-gw1/
  test_wire_dump_answers_with_th0/osmose.ctl
  ```

  `control/paths.too_long()` is pure and is asked BEFORE Qt is. It answers
  with a sentence carrying both numbers and what Qt would have said, because
  the only useful form of this refusal is the one that says *"116 bytes,
  ceiling 103"* — "too long" sends the reader to a header file. The tests take
  a short `tempfile.mkdtemp(prefix="osm")` instead of `tmp_path`, and say why
  in the fixture's own docstring.

  The shorter of the two limits is used, because a path that binds on Linux
  and not on macOS is worse than one refused on both. `/run/osmose/osmose.ctl`
  is 22 characters, so the appliance is nowhere near it — a `--socket` under a
  deep home directory can be.

### A CLIENT THAT IS STILL PUMPING ITS EVENT LOOP IS NOT A SLOW CLIENT

- **A CLIENT THAT IS STILL PUMPING ITS EVENT LOOP IS NOT A SLOW CLIENT.**
  Measured 2026-08-05, against the control socket's per-client bound.

  The design's §6 hazard is real and the bound works. What the measurement
  added is the SHAPE of what it catches. One followed log line is 112 bytes;
  `MAX_UNSENT_BYTES` is 262,144 and the drop fires at 262,192 — one line past
  it. Pushed inside a single `poll`, with no return to the event loop between
  writes:

  | lines in one poll | bytes offered | dropped | backlog at the drop | frame cost |
  |---|---|---|---|---|
  | 1,000 | 112,000 | no | — | 3.0 ms |
  | 2,000 | 224,000 | no | — | 5.7 ms |
  | 3,000 | 336,000 | **yes** | 262,192 | 7.3 ms |
  | 5,000 | 560,000 | **yes** | 262,192 | 7.1 ms |
  | 20,000 | 2,240,000 | **yes** | 262,192 | 8.8 ms |

  **The cost is O(ceiling) and not O(backlog)**, because the push breaks at
  the first refused write rather than finishing the batch — 20,000 lines cost
  8.8 ms where 3,000 cost 7.3.

  **And now the part that is easy to get wrong.** A peer that is still running
  its own Qt event loop but never calls `readAll` is **not** dropped: Qt's
  `QLocalSocket` reads from the OS into an unbounded INTERNAL read buffer on
  its behalf, so the kernel keeps taking bytes and the server's
  `bytesToWrite()` stays near zero. **22 MB crossed one in 1.85 s with no
  drop.** The bound catches a client that has STOPPED — the case that would
  otherwise grow Qt's send queue without limit. A client that is merely slow
  to read is bounded by its own memory, not by ours, and that is stated here
  rather than discovered later.

  The ceiling also has to sit ABOVE the largest legal reply, or a client is
  dropped for asking a permitted question: `wire.tail 2000` is roughly 200 KB,
  and `tests/test_control_server.py` asserts the constant against that.

### `nc -U` CLOSES THE INSTANT STDIN ENDS

- **`nc -U` CLOSES THE INSTANT STDIN ENDS**, so a piped request to the control
  socket prints nothing and looks exactly like a dead socket:

  ```
  $ printf '{"id":1,"cmd":"hello"}\n' | nc -U /run/osmose/osmose.ctl
  $                                     # ...and that is a WORKING socket
  ```

  The server answers; `nc` has already gone. `-i` gives it an idle timeout to
  wait through, and that is what makes the protocol drivable by hand — which
  is the whole argument §3 of the design makes for line-delimited JSON over
  any framing that is faster on paper:

  ```
  $ nc -U -i 2 /run/osmose/osmose.ctl < requests.txt
  {"ok":true,"version":"2.6.1+4.g62db5a8","protocol":1,…,"id":1}
  {"ok":true,"pieces":["lissajous","partials",…,"chain"],"id":2}
  ```

### GRAPHVIZ `splines=ortho` SILENTLY DISCARDS EVERY PORT

Measured 2026-08-12 on `presets/30-000.json`, graphviz 15.1.1, before
`gen_preset_blocks.py` was moved off `dot`.

The generated source named an exact socket on both ends:

```
touch:x:e -> OscFil1:in13:w
```

The SVG `dot` emitted for that same edge:

```xml
<title>touch:e-&gt;OscFil1:w</title>
```

Both port names are gone. No warning, no error, no exit code — the ports are
parsed, accepted, and thrown away by the ortho router. What survives is read
as a compass point, which is why the tail looks like it kept something.

The consequence, counted rather than eyeballed. An edge point strictly inside
a box's own rectangle is a line drawn across it:

| `splines=` | edges over a box |
|---|---|
| `ortho` (what shipped) | **26 of 71** |
| `spline` | 16 of 71 |
| `polyline` | 14 of 71 |
| `curved` | 17 of 71 |

**No spline mode fixes it, because the router was never the cause.** The
master chain was pinned `{rank=same}` under `rankdir=LR`, which stacks nine
boxes into one column and turns the eight edges chaining them into flat
intra-rank edges drawn straight over their neighbours. The `weight=20` on
them is inert between same-rank nodes.

Graphviz also has no rounded-corner option for orthogonal edges at all.

**What it does NOT cover:** ports are honoured under every other spline mode
— this is specific to `ortho`. And the count above is one preset; the ELK
replacement was checked against all 609, at 0.

### ELK IGNORES AN OPTION ID IT DOES NOT KNOW *AND* AN UNPARSEABLE VALUE ON ONE IT DOES

Verified against elkjs 0.12.0, both directions:

```js
{"elk.no.such.option.at.all": "17"}      // -> identical layout, no error
{"elk.spacing.nodeNode": "not-a-number"} // -> lays out at ELK's OWN default
```

The second is the sharper one: it does not keep the 28 that was asked for, it
discards the value and silently uses the default, so a configured layout
quietly stops being the one that was configured. `elk.knownLayoutOptions()`
returns canonical `org.eclipse.elk.*` ids, so grepping it for
`elk.spacing.nodeNode` finds nothing and proves nothing either way.

`tests/test_elk_bridge.py::test_every_elk_option_we_set_changes_the_geometry`
drives every key in `ELK_ROOT` twice with deliberately different values and
demands the geometry move. **It found four dead options in the table that was
about to ship:**

| option | why it does nothing here |
|---|---|
| `elk.spacing.edgeEdge` | `layered` routes by LAYER; `elk.layered.spacing.edgeEdgeBetweenLayers` is the one that bites |
| `elk.spacing.portsSurrounding` | inert under `FIXED_POS` — each port's exact position is given, so there is nothing to space |
| `elk.layered.spacing.baseValue` | a default for four `elk.layered.spacing.*` values, all four of which are set explicitly |
| `elk.layered.crossingMinimization.strategy` | not a geometry knob at all — see below |

Two ways to write this test so it lies rather than fails, both hit first:

1. **Comparing the whole returned object.** ELK echoes `layoutOptions`
   straight back, so a deliberately bogus id scores as live. Compare
   COORDINATES only.
2. **Omitting edge LABEL positions from the digest.** The two options that
   place labels — `elk.spacing.edgeLabel` and
   `elk.layered.edgeLabels.sideSelection` — then report as inert. An
   incomplete digest accuses the subject of the digest's own gap.

Three further options (`elk.spacing.labelNode`, `elk.layered.mergeEdges`,
`elk.edgeLabels.inline`) are real ids that change nothing on this graph
shape, and are named in `elk_bridge.ELK_ROOT`'s own comment so nobody adds
them back.

**What it does NOT cover:** "does nothing" is measured on a graph shaped like
a real preset — 28 boxes, 99 edges, containers, fixed ports, layer-skipping
edges. A four-box toy reported `thoroughness` and `nodeNodeBetweenLayers` as
inert too, which was the toy's fault. Re-measure on a representative graph
before deleting an option.

### ELK ANSWERS IN RELATIVE COORDINATES, AND THE EDGE'S FRAME IS NOT THE NODE'S

Two different frames, and mixing them writes a checker that passes on
everything:

- a node's `x`/`y` are relative to its **parent**
- an edge section's coordinates are relative to the edge's own `container`,
  which under `INCLUDE_CHILDREN` is the **lowest common ancestor** of its
  endpoints — not the root, and not either endpoint

`elk_bridge.absolutise()` walks the tree once and returns every node's origin;
`edge_segments()` reads `edge["container"]` for the offset rather than
assuming.

**A checker with no known-positive is not a checker.** `overlaps()` returning
`[]` unconditionally would satisfy every other assertion in the suite for
ever, so `test_the_overlap_checker_can_actually_fail` takes a clean layout,
hand-places a box on the middle of a routed segment, and demands a complaint
naming it.

The segment test is EXACT rather than conservative, and only because the
routing is orthogonal: every segment is axis-aligned, so a segment's bounding
box *is* the segment. It would be an over-approximation for splines.

### UNDER `INCLUDE_CHILDREN`, EVERY HIERARCHICAL CHILD MUST USE THE SAME CROSSING-MINIMISATION PROCESSOR AS THE ROOT

```
org.eclipse.elk.core.UnsupportedGraphException: The hierarchy aware
processor LAYER_SWEEP in child node G-unlayered[n_root.out.lr,
n(external_port)_-1] is only allowed if the root node specifies the same
hierarchical processor.
```

Setting `elk.layered.crossingMinimization.strategy` on the root alone, while
the containers keep the default, throws. So the option is load-bearing as a
CONSISTENCY requirement and cannot be judged by "does the geometry move" —
it gets its own test.

It is also **the only case found where ELK complains about anything at all**,
which makes it the one exercise of `elk_layout.mjs`'s exit-3 path. That path
exists because the exception's `.stack` is tens of kilobytes of minified GWT;
only `.message` is worth printing.

### NOTHING MEASURES THE TEXT ANY MORE

graphviz measured its own HTML-like table labels and sized the node from
them. ELK takes a `width` and a `height` and nothing else.

**This is the one defect the overlap invariant cannot see.** A box measured
too small is laid out perfectly — ELK placed exactly the rectangle it was
given — and then spills its text over the very wires the invariant exists to
keep clean, while reporting zero violations. The rule is therefore
structural rather than a habit:

> `blocks_draw.text_width()` is the ONLY function allowed to measure text,
> and `Box.svg()` is the ONLY place allowed to draw a box.

`Box.elk()` and `Box.svg()` both read `self.width` and `self.row_y(i)`, and
`test_elk_ports_and_drawn_ports_are_the_same_numbers` asserts the port ELK
routes to is the port drawn.

The metrics are the Adobe Helvetica advance widths, 1/1000 em, regular and
bold, read off the real fonts rather than typed from a document. Measured on
this machine 2026-08-12:

| font | vs the table |
|---|---|
| Helvetica.ttc | **0.00%**, all 95 codepoints |
| Arial.ttf | **0.00%**, all 95 codepoints |
| Menlo.ttc (mono) | −0.01% against a flat 602/1000 |
| SFNS.ttf (= CSS `-apple-system`) | **+7.9%** |

Helvetica and Arial agreeing EXACTLY is what makes
`font-family="Helvetica, Arial, 'Liberation Sans', sans-serif"` safe rather
than hopeful — and the SFNS row is why the `<svg>` pins that family instead
of inheriting the page's own. An inherited body font makes every box visibly
loose on a Mac and differently wrong on the Pi.

Four defences, strongest first:

1. `textLength` + `lengthAdjust="spacing"` on every `<text>`, so the browser
   forces each run to the width the layout was computed from, whatever font
   resolves. Measurement and rendering then agree by construction.
2. the pinned `font-family`, above.
3. a `clipPath` per box — even a catastrophic metric cannot put a glyph
   outside its own rectangle.
4. `test_a_box_is_never_narrower_than_its_widest_row`.

The table is UNKERNED, so it over-estimates on real text (worst measured
case ~1.9% on a realistic string). That is the safe direction: a box comes
out slightly roomy, never slightly tight. A codepoint outside 32..126 — an
arrow, a middle dot, a sharp, all of which appear in this diagram's own text
— is measured as the WIDEST ordinary glyph rather than the average, for the
same reason.

**What it does NOT cover:** none of this has been looked at on the Pi, where
the fonts differ (see the trap about Piboto Condensed). The generator is a
Mac-side document tool and nothing renders it on the panel.

### THE HEADER IS READ, NEVER SHIPPED

- **THE HEADER IS READ, NEVER SHIPPED.** `HakenMidi.h` is Haken Audio's
  copyrighted protocol header with no licence grant, and until 2026-09-29
  this tree carried a transcription of it: a generated module of its id
  names and value words, the enums typed out in `osmose/wire/haken.py`, and
  its sentences quoted in help text and docs. Now whoever installs the
  project obtains the 10.52 header themselves (`INSTALL.md` § 1a),
  `scripts/gen_haken_header.py` derives ONE data file from it —
  `~/.osmose/haken-header.json` by default — and `osmose/wire/haken_header.py`
  is the only reader. `haken.py` and `matrix_names.py` call its `require()`
  at import, so the app, every script and every stray import refuse the
  same way without it: the obtaining instructions on stderr, exit status 3,
  no traceback. `tests/conftest.py` asks first and calls `pytest.exit` once.

**Why a data file and not a generated module.** A `.py` under the package
ships in the wheel whatever `pyproject.toml` says — `build_py` takes every
module it finds, and only a custom build step in a setup script — which this
tree has never had — could exclude one. A data
file ships only if `package-data` names it, and `include-package-data`
plus a stale `*.egg-info/SOURCES.txt` can still drag one in, so
`tests/test_packaging.py` builds the wheel and ASSERTS the JSON's absence.
The file is gitignored; `test_haken_header.py` asserts it is untracked.

**Two 10.52 copies exist and they are not byte-identical.** The Haken
Editor build-1052 download carries the header as Windows-1252 with CRLF
(108,416 bytes, raw sha256 `b7421dcd47f2…`); pachde-CHEM's `boneyard/`
copy was re-encoded upstream to UTF-8 with LF and its two curly quotes
(line 401) came through as U+FFFD (106,719 bytes, raw `76bce1deb606…`).
Decoded, transliterated through the table `scripts/ascii_vendor.py` always
had, and LF-ended, they are the same 1,701 ASCII lines: canonical sha256
`5c97aa465dc5…`. The pin is on THAT text; the raw hash is recorded as
provenance and never compared against. pachde-CHEM's `src/em/HakenMidi.h`
is 10.7x (1,852 lines, 1999-2026) and fails the pin by itself — no version
sniffing.

**The Pi never holds the header.** `scripts/deploy.sh` resolves the derived
file through the loader's own search, checks it against the header when
one is on the dev machine, copies it to `osmose/wire/haken-header.json`
BEFORE the rsync (the `_version.txt` precedent), and aborts with nothing to
stage — `--delete` would otherwise strip the Pi's copy. It also excludes
`ref/`, which every deploy had carried to the appliance in full, header
included. `install.sh` checks the tables in phase 5; `session.sh` sleeps a
minute on exit 3 instead of reprinting the instructions every two seconds.
Worktrees have no `ref/`, so the generator walks UP for one; the loader's
`~/.osmose/` default is what lets one derivation serve every worktree.

**What the parse found.** The retired `scripts/gen_matrix_names.py`
harvested the s_Mat_Poke VALUE blocks from the banner to the END of the
file, so `s_Conv_Poke`'s `id_c_dat3 = 7` merged into matrix id 7
(`idSwTogInst`), the density check saw a collision, and the real
three-word vocabulary (`octPedSw`/`octPedTog`/`octPedInst`) was thrown
away for the life of that table. The generator parses the whole file into
its banner sections, and a key is a key only within its own. `R_mask`, a
bit mask one past `R_longRev`, is dropped by name the way `rDials` is.

**What it does NOT cover:** the loader trusts the JSON's recorded canonical
hash and schema; it does not re-hash a header, because the Pi has none.
`--check` needs the header and skips BY NAME where there is none.

### THE HEADER'S WORDING NEVER ENTERS THE TREE, AND THE GATE READS THE JSON, NOT A LIST

- **THE HEADER'S WORDING NEVER ENTERS THE TREE, AND THE GATE READS THE
  JSON, NOT A LIST.** `tests/test_haken_header.py::test_no_header_wording_is_in_the_tree`
  takes every comment of the LOADED header — the trailing note on each
  enumerator, its continuation lines, every comment-only line — normalises
  it (lower case, whitespace collapsed, quotes and dashes folded), keeps
  what is 24 characters or longer and not merely a list of identifiers, and
  asserts none of it occurs in any file `git ls-files` names. 1,073 phrases;
  the day it was written, 171 hits in 42 files, every one rewritten as this
  project's words with the line cited, or a removal marker where the file
  is a dated snapshot.

**Why 24, and why no allow-list.** Below 24 characters the header's captions
are ordinary English — "compressor ratio", "light action", "eq frequency" —
and a gate there would fail on prose that owes the header nothing; those
short captions are policed by hand. Above it, every collision found was a
quotation. An allow-list would be a second vocabulary nobody argues with
again: a generic phrase that trips the gate gets the project's text
reworded, which is cheap, and the report names each hit.

**Why the JSON and not `ref/`.** The gate must run wherever the suite does —
CI, a clone that followed INSTALL.md, the dev machine — and none of those
is promised a `ref/`. The derived file IS the header's text, so reading it
is the same check with no second source to drift.

**What replaces a quotation.** Identifiers, numbers, expressions
(`W+X+Y+Z`) and line citations are facts and stay. A document that needs
the header's own line says `python3 scripts/gen_haken_header.py --show
idFormOp`, which prints it from the reader's copy. Help text on the panel
composes the project's sentence with `haken_header.note(...)` at import,
so the header's words can still reach the screen — from the reader's file,
never from the tree.

**What it does NOT cover:** a quotation split across two string literals or
wrapped with intervening markup normalises to something the phrase search
does not see; the sweep that emptied the gate went through every site by
hand, and the policy — no quotations — is what the next reader holds to.
