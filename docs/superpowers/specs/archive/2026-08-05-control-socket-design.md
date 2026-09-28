# A remote-control socket — design, 2026-08-05

**Asked for by the owner**, verbatim in substance: a remote-control API on a
socket at `/var/run/osmose.ctl` that can trigger screensavers, pause MIDI I/O,
act as a MIDI proxy so the app can run locally on the Mac and still reach the
instrument, open and close dialogs, and fetch the logs or the MIDI circular
buffer — **all without restarting the app**.

Four decisions were put to the owner before anything was designed. Their
answers are §0, and each one is load-bearing.

---

## 0. What the owner decided

| | |
|---|---|
| **Socket path** | `/run/osmose/osmose.ctl`, via a `tmpfiles.d` rule in `install.sh` |
| **Cross-host** | **TCP with a token** — *not* the ssh forwarding that was recommended |
| **Contention** | **all three modes, chosen at handshake** — and *"have the screen show remote control status when yielding or offline"* |
| **Scope** | phased: the control verbs first, the MIDI proxy second |

The contention answer is wider than any option offered, and it is the better
shape: the mode is a property of a *connection*, not of the build.

---

## 1. The correction that came first

**`/var/run/osmose.ctl` cannot be created by this app.** Read off the Pi
2026-08-05: `/var/run` is a symlink to `/run`, which is `drwxr-xr-x root root`,
and the app runs as `rhooper` (uid 1000) under lightdm. Binding a socket there
needs root, which this app does not have and should not want.

`install.sh` already does root work at install time, so the fix is one file:

```
# /etc/tmpfiles.d/osmose.conf
d /run/osmose 0700 rhooper rhooper -
```

`systemd-tmpfiles` recreates that directory on every boot, which is the whole
reason to use it rather than `mkdir` in a session script — `/run` is a tmpfs
and does not survive a reboot.

**Fallbacks, in order**, because a Mac has no `/run/osmose` and a Pi whose
`install.sh` has not been re-run does not either:

1. `--socket PATH`, if given
2. `/run/osmose/osmose.ctl`, if the directory exists and is writable
3. `$XDG_RUNTIME_DIR/osmose.ctl`, if that is set
4. `$TMPDIR/osmose-$UID.ctl` — the Mac's answer

The path actually chosen is **printed in the startup banner**, because a socket
nobody can find is the same as a socket that is not there, and this project has
a standing rule that *missing* and *not yet stated* must not look alike.

**The flag is `--socket`, not `--control`** — settled 2026-08-05, the client
already used the clearer of the two. `--control-tcp` keeps its name.

**Rule 4 carries the uid IN THE NAME**, because `/tmp` is shared: two accounts
on one machine must not collide, and the first one there would otherwise own a
socket the second cannot replace.

### The banner line is a CONTRACT

`osmosectl` mirrors this *predicate* — the same four candidates in the same
order — and deliberately does **not** connect to "the first path that has a
socket on it". That rule reaches a stale `$TMPDIR` socket left by an older run
while the app listens on `/run/osmose`: silently, and looking exactly like
success.

The consequence is that a `--socket PATH` given to the app **cannot be derived
by the client at all**. So the line prints unconditionally, path verbatim,
*including when the bind fails* and saying why. A socket that failed to open
and said nothing is the one state neither end can diagnose.

### A unix socket path has a hard 104-byte ceiling

Found in implementation, 2026-08-05. It is `sun_path` in `struct sockaddr_un`
— 104 bytes on macOS, 108 on Linux — and **Qt reports one byte over as
`QLocalServer::listen: Name error`**, with no length, no path and no mention of
a limit. It reads like a permissions problem.

It is not hypothetical: every socket test in the suite failed on its first run,
because pytest's `tmp_path` on macOS is ~140 characters.
`control/paths.too_long()` is asked *before* Qt is, and answers with both
numbers and with what Qt would have said. `/run/osmose/osmose.ctl` is 22
characters, so the appliance is nowhere near it — a `--socket` under a deep
home directory can be.

---

## 2. Transport and who is allowed to talk

### The unix socket is always there

Mode **0600**, inside a **0700** directory. On a single-user appliance that is
the whole access control, and it is honest: anyone who can open that socket
could already run the app themselves.

### TCP is opt-in, tokened, and refuses to start without one

The owner chose TCP over ssh forwarding. That is a real listening port that can
change the instrument's presets, so the terms are strict:

- **`--control-tcp [ADDR:]PORT` is off by default.** No port, no listener.
- **A token is mandatory.** `~/.osmose/control.token`, mode 0600, 32 random
  bytes hex-encoded, generated on first use and never regenerated silently.
  **Starting a TCP listener with no token file is a fatal error, not a
  warning** — the failure mode of a warning is an open synthesiser.
- **The token is never in argv.** `/proc/*/cmdline` is world-readable on the
  Pi, so a `--token` flag would publish it to every process on the box. File
  only.
- **Comparison is `hmac.compare_digest`.** A token checked with `==` leaks its
  prefix by timing, and this one guards an instrument on a LAN.
- **Bind address is explicit.** `--control-tcp 5510` binds `127.0.0.1`;
  reaching it from the Mac takes `--control-tcp 0.0.0.0:5510`, so exposing it
  to the network is something somebody typed.
- **The unix socket never asks for a token.** Reaching it already required
  being the app's user.

**What this does not protect against**, stated because it is real: the token is
sent in clear over TCP and every subsequent byte is in clear too. On a home LAN
that is the owner's call; it is written here so it is a choice rather than an
assumption. The ssh route remains available to anyone who prefers it — the unix
socket is still there, and `ssh -L` still forwards it — it simply is not the
one being built.

---

## 3. The protocol

**Line-delimited JSON, UTF-8, one object per line, in both directions.** No
second framing, no binary path, no dependency.

Justified by measurement rather than taste. A whole configuration dump is ~620
MIDI messages; as JSON with a byte array each that is roughly 37 KB, delivered
over a unix socket in well under a millisecond. `time_ring.py` puts a ring
append at 0.585 µs and a 50-message read at 0.099 ms. **Nothing in this
protocol is within two orders of magnitude of a rate where framing overhead is
the cost**, so the simplest framing that a human can read with `nc` wins.

```jsonc
// request
{"id": 7, "cmd": "saver.start", "piece": "aurora"}
// reply — `id` echoes, always
{"id": 7, "ok": true, "piece": "aurora"}
{"id": 7, "ok": false, "error": "no such piece", "detail": "…"}
// unsolicited — NO id, and that is how a client tells them apart
{"event": "log", "line": "…"}
```

**Every reply carries the `id` it answers and unsolicited traffic never has
one.** A client that matched replies by arrival order would break the first
time a `log.follow` line landed between a request and its answer.

**`hello` and `bye` are ordinary requests.** Both carry an `id` and both are
answered. An earlier draft showed `hello` without one, which contradicted the
paragraph above it: a hello reply with no id is indistinguishable from an event
by the rule this protocol tells clients to use. (A client need not *wait* for
`bye`'s reply before closing.)

**The `id` is taken before anything else is checked.** A client that sent
`{"id": 7, "cmd": "nonsense"}` gets its 7 back, or it has an outstanding
request it can never retire. Only a line that is not a JSON object at all
answers with no id, because there was nowhere to read one from.

### The argument names, because a verb line does not state them

**THIS TABLE EXISTS BECAUSE §5's NOTATION IS NOT A SIGNATURE.** `log.tail N`
says there is an argument and does not say what it is called, and two honest
implementations produced `{"n": 40}` and `{"count": 40}` — found by the client
being written against this document in parallel with the server, which is the
whole reason that was worth doing.

| verb | field(s) |
|---|---|
| `saver.start` | `piece` — string, optional; absent means "whatever is next" |
| `log.tail` | `count` — int |
| `wire.tail` | `count` — int |
| `wire.since` | `seq` — int |
| `wire.dump` | `format` — `"midi"` or `"json"` |
| `view.page` | `page` — string |
| `view.detail` | `view` — string |

`count` in both tail verbs rather than `n`, because the one thing worse than an
unstated name is two verbs disagreeing about the same idea.

### An error names what it refused, in a field

```jsonc
{"id": 1, "ok": false, "error": "instrument held",
 "detail": "held by `osmosectl 2.6.1` in yield since 14:02:11",
 "holder": {"client": "…", "mode": "yield", "since": "14:02:11"}}
```

`detail` is a sentence for a person; **`holder` is structured because "name the
holder" is a requirement somebody may want to ACT on**, and a prose-only field
cannot be acted on. This paragraph exists because the first draft required the
information and gave it nowhere to go.

### Handshake

The first line from a client must be `hello`, and nothing else is served until
it succeeds:

```jsonc
{"id": 1, "cmd": "hello", "token": "…", "client": "osmosectl 2.5.0",
 "instrument": "share"}
```

**`hello` is an ordinary request and carries an `id`** — settled 2026-08-05.
The example here originally omitted it, which contradicted the rule two
paragraphs up: the *absence* of an id is how an event is told from a reply, so
a hello reply with no id is indistinguishable from an event.

`instrument` is the owner's three modes:

| | what the Pi's app does | panel |
|---|---|---|
| `share` | **nothing changes** — it keeps polling, sweeping and drawing | unmarked |
| `yield` | stops its own SENDING; keeps hearing and drawing, so the panel stays a live mirror | `REMOTE` |
| `offline` | stops sending AND stops applying — the panel freezes at its last state | `REMOTE · OFFLINE` |

**`share` is the default**, because it is the no-op: a client that says nothing
about the instrument changes nothing about it.

**Only one connection may hold `yield` or `offline` at a time.** A second
attempt is refused, naming the holder and when it connected — a refusal that
does not say who is holding the thing is an invitation to guess, and the guess
on a one-user appliance is *"it must be stuck"*, followed by a restart of the
app that was working perfectly.

**The refusal carries the holder as FIELDS as well as prose** — settled
2026-08-05, because the requirement gave that information nowhere to go:

```jsonc
{"id": 1, "ok": false, "error": "instrument held",
 "detail": "held by `osmosectl 2.6.1` in yield since 14:02:11",
 "holder": {"client": "osmosectl 2.6.1", "mode": "yield", "since": "14:02:11"}}
```

*"Name the holder"* is a requirement somebody may want to act on, and a client
that wanted to wait for the holder to let go should not have to parse English.

**The mode is a property of the CONNECTION, so dropping it releases the mode.**
That is what stops a client crashing mid-`offline` from leaving the panel
frozen for ever — which on an appliance with no keyboard would need a power
cycle to clear.

The reply states the version, the firmware if known, the loaded preset, the
mode granted, and every client currently attached.

---

## 4. What the panel shows, and why it is not a new mechanism

The owner asked for the screen to show remote-control status. It reuses the
FAULT badge's shape beside the OSMOSE wordmark, with two differences:

- **It persists.** FAULT flashes for `FLASH_S` = 4 s because it reports an
  event; this reports a *state*, and a state indicator that times out is a lie
  the moment it does.
- **It is drawn only for `yield` and `offline`.** `share` changes nothing about
  the instrument, so marking it would train the eye to ignore the badge.

**It rides the tick, not a QML `Timer`.** That is the standing rule
(`test_a_frozen_surface_has_NOTHING_still_moving_in_it`), and the FAULT flash
already works this way through `Log.poll`.

**Tapping it opens INFO**, listing who is attached, in what mode, since when.
Same OPEN FIRST, AIM SECOND ordering the fault flash needs: `detailOpen`'s
setter resets `detailView`, so the view must be set after the open.

---

## 5. Phase 1 — the verbs

| verb | reaches |
|---|---|
| `hello`, `bye`, `status` | — |
| `saver.list` / `saver.start [piece]` / `saver.stop` | `IdlePolicy.sleep_now()` / `wake()` |
| `midi.pause` / `midi.resume` | the outbound gate, local only |
| `view.page NAME` / `view.detail VIEW` / `view.close` | existing `ViewState` slots |
| `log.tail N` / `log.follow` | `log.ring()`, already thread-safe |
| `wire.tail N` / `wire.since SEQ` / `wire.stats` | `wire.ring.Ring` — `cursor`, `since`, `tail` |
| `wire.dump [midi\|json]` | `Ring.write_midi` / `write_json`, returning the path |

### The argument names, settled 2026-08-05

The table above says `log.tail N` and `view.page NAME` and never said what the
arguments are *called* — the gap where two honest readings do not
interoperate. Seven of these were found by the client agent and all seven were
settled by the owner. They are now the specification:

| verb | field(s) |
|---|---|
| `saver.start` | `piece` — optional; absent means *whatever is next* |
| `log.tail` | `count` |
| `wire.tail` | `count` |
| `wire.since` | `seq` (plus `limit`) |
| `wire.dump` | `format`: `"midi"` or `"json"` (plus `port`) |
| `view.page` | `page` |
| `view.detail` | `view` |
| `log.follow` | `on` (default true), `backlog` (default 0) |

`count` rather than `n` in both tail verbs, because two tail verbs that
disagreed with each other would be the worst possible place to save two
characters.

**`bye` is answered** — `{"id": N, "ok": true}` — and then closed. The client
does not wait for it, so the server does not block on the client reading it;
but a request that got no answer at all would leave a well-behaved client
waiting out a timeout for a verb that worked.

**`view.*` is a NAMED SET and never "invoke any slot by objectName".** A
generic invoker is an unbounded surface that no test can sweep, and the press
sweep is this project's evidence that a control works. Every `view` verb maps
to a slot the panel itself already drives.

**The verb table is DATA, in `control/protocol.py`, and `qt/control.py` holds
one handler per name.** A test asserts the two sets are equal: a verb declared
and not implemented answers `unknown verb` to somebody holding the
documentation, and one implemented and undeclared is a surface nothing can
sweep.

**Nothing in phase 1 sends a byte to the instrument** except `midi.resume`
releasing what was already queued. Phase 2 is where that changes.

### Not in phase 1

The MIDI proxy. It is the whole of phase 2 and it is where every
instrument-safety question lives.

---

## 6. Threading — the constraint that shapes the implementation

**`QLocalServer` and `QTcpServer` live on the GUI thread and integrate with
Qt's event loop, so there is no second thread.** That sidesteps the standing
rule that a Qt model must never be pushed into from off the GUI thread — the
one that forced `models/eventlog.py` to drain the log ring *on the tick*
instead of taking records where they land.

The price is the opposite hazard: **a slow client must never block the panel.**

- Writes are non-blocking, into a **bounded per-client buffer**.
- A client whose buffer fills is **disconnected**, with a log line saying so.
  A follower that cannot keep up is not a reason to drop frames on a
  touchscreen.
- `log.follow` and any future stream are subject to the same bound.

---

## 7. Where the code lives, against `test_layering.py`

That test is the point of the package: `qt/` is the only layer allowed to know
Qt exists, and it **may not import `wire/`** — it wants an instrument, not a
protocol.

So the feature splits:

- **`osmose/control/protocol.py`** — pure. Encoding, decoding, the verb table
  as data, the error shapes. No Qt, no `wire`, no `core`. Testable with two
  strings and no display.
- **`osmose/qt/control.py`** — the servers and the bindings, in the one layer
  allowed to hold a `QTcpServer`.

The ring, the engine and the idle policy are **handed in as objects**, never
imported — which is exactly how `osmose/qt/models/wire.py` already reads
`wire/ring.py`'s live API without importing `wire`.

**`test_layering.py` gains a rule for `control/`**: it may reach the logger and
nothing else of ours. Adding the package without adding the rule would leave
the new layer the only unpoliced one.

### The client

`scripts/osmosectl.py` — one script, stdlib only, so it runs on a Mac
with no virtualenv. It is also the thing that makes the socket testable by
hand, which the owner will want long before any of this is finished.

**AMENDED, SAME DAY: stdlib-only did not survive the day it was written.**
The owner, asked directly whether the property should hold against `click`
(for real shell completion and a `Group` that shows help on bare invocation
rather than an argument-count error): *"a virtualenv is always desirable for
running things."* `osmosectl.py` now needs this project's own `.venv`, same
as everything else here. What survives from this paragraph is the SECOND
sentence — the script is still the hand-driven way to test the socket — and
the reasoning for the trade this paragraph made is worth keeping precisely
because it was overturned on purpose rather than by drift.

---

## 8. Rejected

- **ssh `-L` forwarding** (recommended, not chosen). Zero new attack surface
  and no token to manage; the owner chose TCP for directness. The unix socket
  still exists, so this route stays open to anyone who wants it.
- **A binary or length-prefixed framing.** §3's measurement says the rate is
  nowhere near needing it, and a protocol you can drive with `nc` is worth more
  here than one that is fast on paper.
- **A worker thread with a queue drained on the tick.** It is the shape
  `models/eventlog.py` uses, and it would work — but Qt's own servers already
  run on the event loop, so the thread would be added only to be worked around.
- **`/var/run/osmose.ctl` with a setuid or sudo helper.** Root, to place a
  socket. `tmpfiles.d` does the same job declaratively and at boot.
- **A generic `invoke(objectName, slot)` verb.** §5.
- **Marking `share` on the panel.** §4.

## 9. Settled during implementation — as this section asked

All three were left open on purpose, to be answered by writing them. They were.

1. **Does `midi.pause` mean the same as `offline`?** No — it means the same as
   **`yield`**, and the prediction was otherwise right: one mechanism, two
   doors. `midi.pause` puts the calling connection into `yield` through the
   *same* claim the handshake uses, rather than beside it.

   That is what keeps the panel badge honest. A way to stop the app sending
   that the badge did not know about would be an unmarked freeze, and §4 is
   explicit that a state indicator which can be wrong is worse than none. It
   also means `midi.pause` obeys the one-holder rule and is released by a
   disconnect, which a bare verb would not have been.

   The mechanism is `core/driver.OutboundHold` — a **second** gate, not the
   recall gate. `RecallGate` is the instrument-safety flag and it is *opened by
   a dump arriving*; anything that borrowed it would be released by the next
   dump. Both are consulted, neither can release the other, and the one place
   they differ is written out: `select_preset` goes through a *closed* recall
   gate on purpose (changing your mind mid-load is a person at the panel) and
   does **not** get that exemption from the hold.

   `offline` is one line on top — `Wiring.set_frozen`, which stops the
   *translation* rather than the engine. Freezing the engine would stop the
   collector and lose exactly the dumps a remote client is watching. Unfreezing
   **re-adopts** the engine's snapshot rather than waiting for the next event,
   because the alternative is a stale picture for up to ten seconds.

2. **What `status` carries**: version, protocol version, instrument
   (`Engine.describe()`), preset, whether MIDI is paused, **where the socket
   is** — a TCP client has no other way to learn it — the TCP endpoint, the
   page and detail view on screen, the saver state, every attached client, and
   **the verb table**, so a client with no documentation can ask the socket
   what it can say.

3. **`log.follow` does not replay, unless asked.** It takes `backlog`,
   defaulting to 0. Replay is friendlier and is also a second way to spell
   `log.tail`, so a client that wants both says so once rather than the
   protocol guessing on its behalf.

## 10. What was measured, 2026-08-05

**The slow-client bound.** One followed log line is 112 bytes on the wire. The
ceiling is `MAX_UNSENT_BYTES` = 262,144, and the drop fires at 262,192 — one
line past it. Pushed inside a single `poll`, 2,000 lines (224 KB) survive and
3,000 (336 KB) do not; the frame cost is **7.3 ms at 3,000 lines and 8.8 ms at
20,000**, because the push breaks at the first refused write rather than
finishing the batch. The bound is O(ceiling), not O(backlog).

The ceiling has to sit *above* the largest legal reply, or a client is dropped
for asking a permitted question: `wire.tail 2000` is roughly 200 KB.

**And what the bound does NOT protect against, stated because it is real.** A
peer that is still running its own event loop but never calls `readAll` is
*not* dropped: Qt's `QLocalSocket` reads into an unbounded internal buffer on
its behalf, so the kernel keeps taking bytes and the server sees almost no
backlog — 22 MB went through one in 1.85 s with no drop. The bound catches a
client that has **stopped**, which is the case that would otherwise grow Qt's
send queue without limit. A client that is merely slow to read is bounded by
its own memory rather than by ours.

**Driven by hand**, against `python3 -m osmose.qt.app --no-midi --socket
/tmp/osm-demo.ctl`: all seventeen verbs answer. `nc -U` works — **with `-i`**,
because `nc` closes the connection the instant stdin ends and the reply arrives
after that, so a bare `printf … | nc -U` prints nothing and looks like a dead
socket.

## 11. Phase 1 as built

| | |
|---|---|
| `osmose/control/protocol.py` | framing, the verb table, the handshake — pure |
| `osmose/control/auth.py` | the token file, and every way it can be wrong |
| `osmose/control/paths.py` | the four rules, `sun_path`, `[ADDR:]PORT` |
| `osmose/qt/control.py` | the servers, `Deps`, one handler per verb |
| `osmose/qt/models/remote.py` | the badge and the listing |
| `deploy/pi/osmose-tmpfiles.conf` | `/run/osmose`, remade at every boot |

`tests/test_control_protocol.py` (66), `tests/test_control_server.py` (46, over
a real socket), `tests/test_remote_badge.py` (15, on a live surface),
`tests/test_outbound_hold.py` (13). **`session.sh` is unchanged**, so no
lightdm restart is needed: the unix socket is on by default and takes no flag.
