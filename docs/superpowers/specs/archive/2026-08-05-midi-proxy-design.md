# The MIDI proxy — design, 2026-08-05

**Phase 2 of the control socket**, named but deliberately not designed in
`docs/superpowers/specs/archive/2026-08-05-control-socket-design.md` §5: *"Not in
phase 1: the MIDI proxy. It is the whole of phase 2 and it is where every
instrument-safety question lives."* This is that design.

**Asked for by the owner**, in substance: run the full Qt UI locally on the
Mac, reaching the real Osmose that stays plugged into the Pi, over the
network, via `osmosectl` — full duplex, both MIDI interfaces, multiplexed
over one link. Three decisions were put to the owner before anything was
designed. Their answers are §0.

---

## 0. What the owner decided

| | |
|---|---|
| **Contention** | A proxy connection **forces `yield` automatically** — not optional, not chosen at handshake like phase 1's three modes |
| **First cut** | **Full duplex from the start** — receive and send both, not a receive-only rung first |
| **Tunnel ownership** | **`osmosectl` manages it** — a `proxy` subcommand owns the `ssh -L` process's whole lifecycle |
| **Transport** | Both routes: the ssh-tunneled unix socket, **and** a direct tokened `--control-tcp` connection |

The last one was a correction made during review: the protocol layer already
does not care which server (`QLocalServer` or `QTcpServer`) carries a verb —
see §6 of the control-socket spec — so restricting the proxy to ssh alone
would have been an arbitrary line this design does not need to draw.

---

## 1. Why `yield` is not optional here

Two processes can now hold a live connection to the same physical
instrument: the Pi's own touchscreen app, and the Mac's proxied copy. If both
could send, they would race to write the same wire — exactly the failure
mode `RecallGate` and `OutboundHold` already exist to prevent for a single
process, now doubled across two.

**Nothing new is built to prevent this.** A MIDI-proxy connection claims
`yield` through the *same* one-holder mechanism the control socket already
has: a second attempt is refused, naming the holder; dropping the connection
releases the mode, because the mode is a property of the connection and not
of a flag. This is the entire answer to *"what stops two senders"* — reuse,
not a new gate.

**And it is the entire answer to *"does the Pi's own screen keep working"*
too.** `yield`'s contract, already written: *"stops its own SENDING; keeps
hearing and drawing, so the panel stays a live mirror."* The owner's own
words mid-design — *"when yield is active, the pi UI should reflect the midi
stream as it changes"* — describe behaviour phase 1 already specified. The
Pi's screen needs no new code to keep mirroring a preset change made from the
Mac; it already mirrors everything it hears, and yield only ever touched
sending.

---

## 2. Data flow

```
real Osmose --USB-- Pi's transport --> Pi's Driver/Collector/Engine
                                         |         |
                                    (unchanged;  (tapped: re-broadcast as
                                     still draws  midi.subscribe events,
                                     off what it  over the tunnel, to
                                     hears)        whichever session holds
                                                   the proxy)
                                         ^
                                         |  midi.send, over the SAME
                                         |  gated Driver.send() a local
                                         |  transport already calls
                                         |
Mac UI (matrix edit, note, recall) -> Mac's ProxyTransport -> tunnel
```

Two listeners, one physical sender. The Pi's own app is a listener now
(`yield`); the Mac's proxied session is the sender. Both draw off the same
underlying live traffic, because both are downstream of the one instrument
that actually produces it.

---

## 3. Protocol additions

Three verbs, added to the existing table in `osmose/control/protocol.py` —
pure data, same shape as every other verb there:

| verb | direction | field(s) |
|---|---|---|
| `midi.subscribe` | client → server | `on` (default true) — claims `yield` as a side effect |
| `midi.unsubscribe` | client → server | — releases the claim, same as disconnecting |
| `midi.send` | client → server | `port` (`"haken"` or `"play"`), `messages` — a LIST of raw messages, each the byte-array shape the wire-ring JSON already uses for one |

**`midi.send` is batched, not one message per call, because `Driver.send()`
already is.** `Driver.send(self, messages)` (`osmose/core/driver.py`) takes an
iterable and applies the gate once per batch, not once per message — a full
patch commit is ~605 messages, and a request/reply round trip over an
ssh-tunneled or LAN TCP connection is not free the way a local function call
is. Sending 605 individually would pay that round trip 605 times for no
reason; one `midi.send` with a 605-long `messages` list pays it once and
hands the whole batch to the exact same `Driver.send()` call a local
transport's own bulk sends already go through. **A single-message send is
just a `messages` list of length one** — there is no separate singular verb
to keep in sync with this one.

Unsolicited traffic, once subscribed, stays PER-MESSAGE rather than batched
in the other direction — there is no equivalent grouping to preserve, because
each inbound byte arrived on the wire as its own event and batching them
would only add latency waiting to fill a batch that serves no reader:

```jsonc
{"event": "midi", "port": "haken", "dir": "in", "bytes": [176, 7, 100], "t": 1725...}
```

This is not a new stream shape. It is the same event/no-`id` rule every
other unsolicited line in this protocol already follows, and the byte
encoding is the one `wire/ring.py` already uses for a captured message — no
second representation to keep in sync.

**`midi.subscribe` taps the existing ring, not a second port listener.**
`osmose/qt/models/wire.py` already reads `wire/ring.py`'s live API —
`cursor`, `since(cursor)`, `tail(n)` — on the tick, bounded, only while a
consumer wants it. The control-socket handler for `midi.subscribe` is a
second consumer of that same API, following the same `MAX_UNSENT_BYTES`
bound and slow-client disconnect rule `log.follow` already has (§10 of the
control-socket spec measured that bound; §8 below states what has to be
re-checked at MIDI's own rate rather than log's).

**`midi.send` calls into the same gated path, never a bypass.** The handler
decodes each entry of `messages` into this codebase's internal message type
and calls `Driver.send()` ONCE with the whole decoded list — the identical
function the local hardware transport calls, and the identical batched shape
it already expects. `RecallGate`, `OutboundHold`, and `router.py`'s refusal
of CC 117/114 outbound all run exactly as they do today, per-message inside
that one call, because there is exactly one `send()` and the proxy is one
more caller of it, not a parallel path with its own copy of the rules.

**Handshake:** `midi.subscribe` implies `instrument: yield` if the client's
`hello` did not already say so; a client that asked for `share` or `offline`
and then sends `midi.subscribe` gets upgraded to `yield` (silently
downgrading a client's own `offline` to `yield` would be a surprise in the
other direction, so `offline` + `midi.subscribe` is refused outright with the
same held-instrument error shape, naming why: sending from a proxy while the
connection also claims the panel is frozen is a contradiction, not a
preference).

---

## 4. Components

| | |
|---|---|
| `osmose/control/protocol.py` | the three verbs added to the existing table |
| `osmose/qt/control.py` | `midi.subscribe`/`unsubscribe` handlers (tap the ring), `midi.send` handler (calls `Driver.send()`) |
| `osmose/wire/proxy_transport.py` *(new)* | the Mac-side `ProxyTransport` — same interface the existing hardware transport implements, so nothing above it (Driver, Collector, Engine, every page) can tell the difference |
| `osmose/qt/app.py` | new `--proxy PATH_OR_HOST` flag, mutually exclusive with `--no-midi` and with real hardware; constructs a `ProxyTransport` instead |
| `scripts/osmosectl.py` | new `proxy` subcommand |

**`ProxyTransport`'s job, both directions:**

- Inbound: receive `{"event": "midi", ...}` lines, decode, hand each message
  into the Mac process's own `Collector`/`Keyboard`/`Dump` machinery exactly
  as if it had arrived on a local port. This is the same seam
  `osmose/core/keyboard.py` already reads real port traffic through — the
  transport changes, nothing downstream of it does.
- Outbound: `ProxyTransport.send(message)` matches `Transport.send()`'s
  singular signature exactly — `Router.send()` calls it once per message,
  inside a tight loop with no I/O between calls — so batching cannot happen
  at that interface. Instead `ProxyTransport` appends each message to an
  internal queue and flushes the whole queue as ONE `midi.send` request on
  the next tick (the same "let the call stack unwind first" pattern
  `Bridge.selectPreset`'s one-frame timer already uses). A 605-message patch
  commit calls `send()` 605 times synchronously inside one `Router.send()`
  loop and is flushed as a single `midi.send` with a 605-long `messages`
  list; a lone note-on flushes alone. **This is what makes the batching in
  §3 real rather than aspirational** — the verb accepts a list because the
  transport that fills it always has one queued up by the time it flushes,
  never because the caller was asked to batch anything itself. The local
  Driver still runs its own `RecallGate`/`OutboundHold` checks before any of
  this, so a doubly-gated message is refused twice in the failure case and
  sent once, still batched, in the success case.

**`osmosectl proxy`, two routes:**

```bash
osmosectl proxy --host synthpi.local                 # ssh -L, then run the app
osmosectl proxy --host synthpi.local --port 5510      # direct tokened TCP, no ssh
osmosectl proxy --host synthpi.local -- --page fx     # extra args passed to the app
```

Route one spawns `ssh -L <tmp-local-sock>:<remote-ctl-sock> synthpi.local -N`
as a supervised child, waits for the local socket to appear, then execs
`python3 -m osmose.qt.app --proxy <local-sock> [extra args]`; on the app's
exit (or a signal) it tears the ssh child down. Route two skips ssh
entirely — `osmosectl` already has the tokened-TCP client logic for phase-1
verbs, and `--proxy host:port` just points `ProxyTransport` at it directly,
reading the token from `~/.osmose/control.token` the same way every other
TCP verb already does. **No new lifecycle to manage in route two**: there is
no child process, so there is nothing to supervise.

---

## 5. Error handling — reuse, not invention

- **Tunnel or TCP connection dies mid-session.** `ProxyTransport` detects the
  read/write failure and surfaces the exact "device missing" state the app
  already has for a genuinely unplugged instrument (`deviceSeen`/offline
  handling) — a proxy losing its link IS the instrument going missing, from
  the Mac process's point of view, and it should look like it.
- **A second proxy attempt while one is active.** The existing refusal shape,
  unchanged: `{"id": N, "ok": false, "error": "instrument held", "detail":
  "...", "holder": {...}}`.
- **`midi.subscribe` after `offline`.** Refused with the same shape, `detail`
  stating the contradiction (frozen panel, live sender) rather than silently
  picking one.
- **The Mac session drops uncleanly** (laptop sleeps, network dies). The
  one-holder rule already releases `yield` on disconnect — this is existing
  phase-1 behaviour, not new — so the Pi's own app resumes sending on its
  next relevant event with no operator action needed. What IS new: if a
  matrix write or preset recall was in flight through the proxy at the
  moment of the drop, it is simply lost, the same as a local hardware
  disconnect mid-write already is. No new recovery mechanism is proposed —
  this project already tells the truth about an interrupted write rather
  than pretending to complete it.

---

## 6. Testing

- **`osmose/control/protocol.py`** — pure encode/decode tests for the three
  verbs, same shape as the existing 66 in `test_control_protocol.py`.
- **`osmose/qt/control.py`** — real-socket tests: `midi.subscribe` claims
  `yield` and is refused a second time by another client; a message
  published on a fake Driver's ring arrives at the subscriber; `midi.send`
  reaches a fake `Driver.send()` and nothing else; `offline` + subscribe is
  refused.
- **`ProxyTransport`** — round-trip test against an in-process fake control
  server: a message sent through the transport arrives at the fake server's
  `Driver.send()`; a message published by the fake server arrives at the
  transport's registered callback. **And the coalescing specifically**: call
  `send()` N times synchronously (simulating a patch commit) before the next
  tick, and assert the fake server received exactly ONE `midi.send` with an
  N-long `messages` list — not N requests. This is the test that would catch
  a `ProxyTransport` that quietly reverted to one request per message.
- **Rate test, not an assumption.** A corpus-replay test
  (`tests/corpus.py`'s existing MPE-playing fixture) driven through
  `midi.subscribe` at the measured **~450 msg/s** live-playing rate (the
  number `docs/superpowers/specs/archive/2026-08-05-control-socket-design.md` §10
  measured for the wire pane), confirming `MAX_UNSENT_BYTES` holds at that
  rate rather than only at `log.follow`'s much sparser one. If it does not
  hold, the bound needs its own per-consumer ceiling rather than one shared
  number — that is a finding this test is specifically meant to produce
  either way.
- **Not tested in CI against real hardware** — no hardware in the suite, as
  everywhere else in this project. `osmosectl proxy --host synthpi.local`
  against the actual Pi, confirming the Mac's MATRIX/FORMULA views track a
  real preset change made from the front panel, is the acceptance check —
  manual, the same as every other hardware-touching claim here.

---

## 7. Out of scope

- Arbitrating more than one Mac proxy session at a time — already refused by
  the existing one-holder rule; no new arbitration is proposed.
- Any change to how `--control-tcp` itself is secured — the token rules
  (mandatory, file-only, `hmac.compare_digest`, explicit bind address) are
  untouched; the proxy is a new set of verbs riding the existing tokened
  listener, not a new listener.
- A receive-only mode. The owner chose full duplex from the start; a
  receive-only rung was offered and declined.

---

## 8. What would change this design

If the rate test in §6 shows `MAX_UNSENT_BYTES` does not hold at MPE-playing
speed over a real wifi link (rather than the loopback/LAN conditions the
existing bound was measured under), the bound needs re-measuring specifically
for this consumer rather than assumed shared with `log.follow`'s. And if
`ProxyTransport`'s round-trip adds latency a player can feel while editing
the matrix live, that is a reason to look at framing (§3's byte-array JSON
encoding) before looking at anything else — the existing protocol's own
argument for staying at line-delimited JSON was a rate two orders of
magnitude below where framing overhead costs anything; a live keyboard
performance at ~450 msg/s is the first consumer of this protocol that gets
close enough to that boundary to be worth re-measuring rather than assuming.
