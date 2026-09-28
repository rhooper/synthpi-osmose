################################################################################
# looper.py — record the wire, filter it, play it back. The first rung of
# docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md §3: "does the
# instrument accept its own performance back at all", and nothing past that
# question. One take, recorded and played back once — no stacking (§4 of the
# design is where the channel-allocation cost of that lives), no clock, no
# decoded event model (§5 is where that is designed, and it is a materially
# larger piece of work than this file).
#
# ─── BYTES, NOT EVENTS ───────────────────────────────────────────────────────
#
# A `Take` is exactly what crossed the wire: an ordered `(message, offset)`
# list, timestamped against the moment recording began. It does not decode
# note-on from pitch-bend, does not know what MPE is, and does not touch
# `core/keyboard.py`'s decoder at all — deciding "bytes or events" is §5's
# question, and converting after the fact loses whatever a decoder could not
# name (the design's own §5.1: a channel-1 macro CC moved mid-take falls
# through `Keyboard.feed` today and a byte-stream recording is the only thing
# that does not silently drop it).
#
# ─── DUCK-TYPED, LIKE keyboard.py ────────────────────────────────────────────
#
# `core/` may reach `osmose.wire` but may import NO third-party package at all
# (`tests/test_layering.py`), so this file never names `mido`: a message is
# whatever `Engine._on_message` was handed, read only through `.type`,
# `.channel` and `.control` — the same duck typing `is_forbidden_outbound` and
# `is_editor_channel` already use, which is exactly why this file can lean on
# them instead of re-deriving the two refusals.
#
# ─── STRIPPING IS APPLIED TWICE, ON PURPOSE ──────────────────────────────────
#
# `strip_forbidden` is a free function — the recorder/engine boundary calls it
# once, right after `Recorder.end()`, so a take that never plays still cannot
# leak a forbidden message to anything that inspects it. `Player.play()` calls
# it AGAIN, defensively, on whatever it is handed: playing back a take is rare
# enough that a second filter pass over it costs nothing (the design's own
# §8, on the "if it never once fires in practice" falsification test), and it
# is what makes "a take must never reach the wire un-stripped" true regardless
# of what the caller remembered to do first — `router.py`'s own header gives
# the reason: "remember not to send that" is not a safety mechanism.
#
# ─── THE PLAYER RESPECTS THE FULL GATE, NEVER THE PROXY'S EXEMPTION ─────────
#
# `Driver.send(..., honour_hold=False)` exists for exactly one caller —
# `Engine.send_raw()`, the remote MIDI proxy's own sending path, because the
# `midi.send` connection asking IS the remote sender `OutboundHold` exists to
# let through (`driver.py`'s own header). This player is the opposite case: it
# is LOCAL front-panel-equivalent playback — the thing a person started by
# holding a button — so it asks with `honour_hold=True` (the default) and gets
# no exemption from either half of `Driver.silent`: not the recall gate, which
# is instrument safety and refuses no caller ever, and not the outbound hold
# either, because a remote client holding `yield` has said the panel is not
# the one driving, and a loop replaying under its own steam is exactly the
# kind of surprise traffic that mode exists to prevent.
#
# ─── A STALLED PLAYBACK CATCHES UP; IT DOES NOT DROP ────────────────────────
#
# `core/clock.py`'s pulse is a REPEATING signal with `MAX_CATCHUP`: firing forty
# missed pulses at once would be worse than losing them, because the arp is
# still running and would lurch. A take is the opposite shape — a bounded,
# one-shot, already-paced recording — so a stall (the recall gate closing
# mid-playback, most likely) is answered by sending everything that fell due
# while it was closed, once, the instant it reopens, rather than dropping any
# of it. Dropping would silently omit part of the very performance this file
# exists to prove plays back; catching up merely delays it, all in one burst
# of ordinary CC/note traffic the wire can carry (at 31250 baud a hundred
# 3-byte messages cost well under 100 ms to physically leave the port, and the
# gate closing for that long is itself the RECALL_SILENCE_S backstop firing —
# already a fault worth logging on its own).
#
# ─── STACKING (§4): ONE SHARED POOL, REMAPPED AT NOTE-ON TIME ───────────────
#
# `docs/superpowers/specs/archive/2026-08-05-looper-sequencer-design.md` §4, implemented
# rather than merely recommended as of 2026-08-06: remap at note-on time from
# one shared free-channel pool spanning live hands and every currently playing
# take; drop the individual note-on when the pool is exhausted; never steal a
# channel that is already sounding a note; live hands always win a contested
# channel over any take. The three policies NOT chosen (refuse the whole take,
# steal a sounding channel) are argued against in the design itself and not
# re-litigated here.
#
# `ChannelPool` is the shared free list — ONE instance, owned by `Engine`,
# handed to every `Player` currently playing. `Player` itself carries the
# per-take half: which of ITS OWN original recorded channels currently holds
# which pool channel (`_active`), and which original channels had a note-on
# the pool refused, so that note's own later release is not sent orphaned
# (`_dropped`).
#
# PREFERS THE TAKE'S OWN RECORDED CHANNEL FIRST. A `Player` built with a
# private pool (every call site before stacking existed, and every direct
# `Player()` in this file's own tests) never contends with anything, so this
# preference always succeeds and playback stays byte-for-byte identical to
# before this pool existed — confirmed against three real captures
# (`keyboard-mpe-haken`, `keyboard-classic-haken`,
# `keyboard-mpe-globalbend-haken`, 47,208 messages combined): not one of them
# ever has two overlapping notes sharing a recorded channel, so the "prefer
# own channel" branch is what actually plays on every existing test, and only
# a genuine collision between two STACKED takes (or a take and a live hand)
# ever reaches for a different one. This is also why stacking cost nothing to
# retrofit onto the first rung's own tests: nothing about a lone take's
# playback path changed, only what happens when a second claimant exists.
#
# PRE-NOTE EXPRESSION HAS NOWHERE TO GO AND IS FORWARDED UNCHANGED, ON
# PURPOSE. A real capture can and does carry bend/pressure/CC 74 on a member
# channel BEFORE that channel's first note-on appears in the SAME take
# (measured: 158 such messages in the first 400 of `keyboard-mpe-haken` alone
# — a recording that began mid-gesture). There is no note yet to attach a
# reservation to, so `_remap` passes these through on their ORIGINAL channel,
# unreserved — exactly what happened before this pool existed. This is a
# known, reasoned gap and not a promise: such a message could in principle
# land on a channel a live hand or another take is using at that instant.
# Nothing in this design closes that gap, because closing it would mean
# buffering expression against a note that has not arrived yet, which is a
# materially larger piece of work than this rung's own channel-allocation
# question, and the same class of "a byte-stream recording cannot always say
# what a message belongs to" limitation §5 already names for the sequencer.
#
# STOPPING (OR RESTARTING) A TAKE MID-NOTE SENDS A CLEANUP NOTE-OFF, FIXED
# 2026-08-06. `stop()` and `play()` (which stops whatever this `Player` was
# already doing before starting fresh — see `play()`'s own docstring) both
# synthesise a release for every entry still in `_active` before touching
# the pool: `.copy(channel=allocated, velocity=0)` off the ORIGINAL note-on
# message `_active` now keeps alongside the pool channel — MIDI's own
# running-status release spelling, which `_is_note_off` already recognises,
# rather than `type="note_off"`, which mido's `Message.copy()` refuses on
# the version this project pins ("copy must be same message type",
# confirmed rather than assumed). `pump()`'s own end-of-take auto-stop
# routes through this SAME `stop()`, so a take whose own RECORDING ended on
# an unreleased note — a real, plausible capture, not only an early manual
# stop — is silenced too, on the tick playback reaches the end of it.
#
# GATED ON `driver.silent` EXACTLY LIKE `pump()`, never forced through a
# closed gate: a cleanup note-off dropped because the gate is shut is
# accepted and not retried or queued, matching every other outbound path in
# this file and this codebase — "remember not to send that" is not a safety
# mechanism, `router.py`'s own words, quoted above for the belt-and-braces
# strip and equally true here. ALL-SOUND-OFF on the next recall
# (`docs/TRAPS_INSTRUMENT.md`) is what covers a note stuck for exactly that
# reason. UNCHANGED BY THIS FIX: the freed pool channel is immediately
# eligible for reuse by a live hand or another take the instant `stop()`/
# `play()` runs, whether or not the cleanup send actually went out.
################################################################################

from dataclasses import dataclass, replace

from ..log import logger
from ..wire.router import is_editor_channel, is_forbidden_outbound

#: Every drop the pool causes goes here, tag `midi` — the same outbound-path
#: convention `driver.py`'s own `log = logger("midi")` uses, matching the
#: design's own instruction that a drop "must be visible, not silent".
log = logger("midi")

#: The shared pool §4 remaps into — member channels, zero-based (wire 2..14),
#: matching `wire/haken.py`'s own `CH_CONTROL = 0` / `CH_CONFIG = 15`
#: convention ("channel 1" / "channel 16") rather than importing it, the same
#: self-contained-constant choice `keyboard.py`'s own `CH_CONFIG` makes: this
#: file shares a wire with the configuration protocol and means nothing to it.
#: `docs/VENDOR_DOCUMENTATION.md` §6.2 (Article 262: individual notes 2-14) and
#: `TODO.md` are the source. NOT the narrower 11-channel variant (2..12) some
#: presets use — the design's own §8 names that as unmeasured and explicitly
#: out of scope; this pool is always the full thirteen.
MEMBER_CHANNELS: tuple[int, ...] = tuple(range(1, 14))

_MEMBER_CHANNEL_SET = frozenset(MEMBER_CHANNELS)


def _is_note_on(message) -> bool:
    """True for a genuine onset — not MIDI's own running-status release
    (`note_on` with `velocity == 0`), the same reading `note_onsets` uses."""
    return (getattr(message, "type", None) == "note_on"
            and getattr(message, "velocity", 1) != 0)


def _is_note_off(message) -> bool:
    return (getattr(message, "type", None) == "note_off"
            or (getattr(message, "type", None) == "note_on"
                and getattr(message, "velocity", 1) == 0))


class ChannelPool:
    """The one shared free-channel pool spanning live hands and every
    currently PLAYING take — §4 of the design. One instance, owned by
    `Engine`, handed to every `Player` it builds; a bare `Player()` (every
    call site before stacking existed) gets a private one of its own instead,
    so it never contends with anything — see the module header.

    OWNERSHIP, NOT A COUNT. `_reserved` maps a channel to WHICHEVER `Player`
    currently holds it, rather than a plain set, because `release_all` must
    free exactly one owner's channels — a `Player` stopping must not free a
    channel a DIFFERENT `Player` is still sounding a note on.

    LIVE HANDS ARE NEVER STORED HERE. They are asked for fresh at every
    `allocate()` call (`live_channels`, off `Keyboard.voices()`) rather than
    reserved in this table, because a live `Voice` can start or end between
    two ticks and a snapshot taken once would blind the allocator to a note
    that just started, or waste a channel a hand just released.
    """

    def __init__(self) -> None:
        self._reserved: dict[int, object] = {}

    def allocate(self, preferred: int, live_channels, owner: object) -> int | None:
        """One channel for a note-on: `preferred` if it is free, otherwise
        the lowest free channel in `MEMBER_CHANNELS`, otherwise `None` — the
        pool is exhausted and the note-on this call exists for must be
        dropped. `live_channels` is asked FIRST at both sites, so a channel a
        hand is using is never handed out under either branch.
        """
        if preferred not in live_channels and preferred not in self._reserved:
            self._reserved[preferred] = owner
            return preferred
        for channel in MEMBER_CHANNELS:
            if channel in live_channels or channel in self._reserved:
                continue
            self._reserved[channel] = owner
            return channel
        return None

    def release(self, channel: int) -> None:
        """Free one channel — the note IT was carrying has just released."""
        self._reserved.pop(channel, None)

    def release_all(self, owner: object) -> None:
        """Free every channel `owner` still holds — `Player.stop()`'s own
        cleanup, so a take stopped mid-note does not strand its channels for
        the rest of the session. See the module header for what this does
        NOT do (silence the note the instrument is still sounding)."""
        for channel in [ch for ch, held_by in self._reserved.items()
                        if held_by is owner]:
            del self._reserved[channel]


@dataclass(frozen=True)
class Take:
    """An immutable, ordered recording: `(message, offset_seconds)` pairs.

    `offset_seconds` is relative to the moment `Recorder.begin()` was called,
    never to wall-clock — a take played back an hour later starts its own
    clock at zero, which is the whole point of recording relative time.

    `duration_s` is the SPAN THAT WAS RECORDED, not `events[-1][1]`: a take
    that ends in silence — the last note released, then a pause before the
    button that stopped it — is longer than its last message, and a player
    that took `events[-1][1]` as "the end" would replay a phrase with its
    trailing silence trimmed off, which is not what was captured.
    """

    events: tuple[tuple[object, float], ...] = ()
    duration_s: float = 0.0

    def __len__(self) -> int:
        return len(self.events)


class Recorder:
    """`begin(now)` / `feed(message, now)` / `end(now) -> Take`.

    Mirrors `core/keyboard.py`'s own shape: `now` is always an argument
    (nothing here reads a clock — `tests/test_scheduler.py`'s rule for
    everything under `core/`), and `feed` is meant to sit on the hot path
    beside `Keyboard.feed()`, called from the same `Engine._on_message`.

    RAW, NOT FILTERED. This is the recording half and it keeps every byte
    exactly as it arrived — including a CC 117 or a channel-16 message, if
    one somehow reached it — because a recorder that silently dropped bytes
    would make `strip_forbidden` untestable: nothing could ever prove the
    filter runs, since the input it exists to catch would never arrive.
    Filtering happens once, explicitly, at `strip_forbidden`.
    """

    def __init__(self) -> None:
        self._started_at: float | None = None
        self._events: list[tuple[object, float]] = []

    @property
    def recording(self) -> bool:
        return self._started_at is not None

    def begin(self, now: float) -> None:
        """Start a new take. Discards whatever an unfinished one was holding —
        there is no punch-in here, only begin/feed/end, once each."""
        self._started_at = now
        self._events = []

    def feed(self, message, now: float) -> None:
        """One message in. Silently ignored while not recording, the same way
        `Keyboard.feed` accepts anything and a caller need not ask first."""
        if self._started_at is None:
            return
        self._events.append((message, now - self._started_at))

    def elapsed(self, now: float) -> float:
        """How long this take has been recording. 0.0 while idle."""
        if self._started_at is None:
            return 0.0
        return now - self._started_at

    def end(self, now: float) -> Take:
        """Finish the take and return it. Raises if nothing was begun —
        a programming error at the call site, not a state the engine should
        ever reach, since it only calls this while `recording` is true."""
        if self._started_at is None:
            raise RuntimeError("Recorder.end() called without begin()")
        take = Take(events=tuple(self._events), duration_s=now - self._started_at)
        self._started_at = None
        self._events = []
        return take


def strip_forbidden(take: Take) -> Take:
    """Every message a take carries, filtered through the router's OWN
    outbound rules before it is ever eligible to play back.

    Both refusals `router.py` already enforces at the wire: `is_forbidden_outbound`
    (CC 117/114, on every channel) and `is_editor_channel` (15/16, this app's own
    configuration traffic, never forwarded). `Router.send` would block CC 117/114
    on its own — this is the belt, not the only strap — but `is_editor_channel`
    is NOT checked there (only `Router.forward` applies it), so a take that
    skipped this step could still put a stray channel-16 byte on the wire
    through `Driver.send`, which does not ask that question. See the module
    header for why this runs a second time, defensively, inside `Player.play`.
    """
    kept = tuple((message, offset) for message, offset in take.events
                 if not is_forbidden_outbound(message)
                 and not is_editor_channel(message))
    return replace(take, events=kept)


def note_onsets(take: Take) -> tuple[tuple[int, float], ...]:
    """Every note-on in a take, as `(note, offset_seconds)` — nothing else.

    NOT a decoded event model — §5 of the design reserves that for the
    sequencer proper (identity, bend, pressure, an editable curve), and this
    is a read-only summary for the first rung's placeholder UI: a compact
    list of onsets rather than a timeline. A note-on with `velocity == 0` is
    MIDI's own running-status spelling of a release and is excluded, matching
    `Keyboard.feed`'s own reading of the same ambiguity.

    Duck-typed via `getattr`, deliberately: a message this take carries that
    is not a note-on at all (a CC, a poly-pressure byte) has no `.note`, and
    reading `.type` first is what keeps this from ever touching a missing
    attribute on one.
    """
    return tuple((message.note, offset) for message, offset in take.events
                 if getattr(message, "type", None) == "note_on"
                 and getattr(message, "velocity", 1) != 0)


class Player:
    """Walks a `Take`'s timeline against wall-clock, one message at a time.

    `pump(driver, now, live_channels)` is meant to be called every tick, the
    same cadence `Driver.tick()` flushes the parameter queue on — never its
    own timer, the way `core/clock.py`'s pulse deliberately is its own timer
    BECAUSE nothing gating the tick would then apply to it. Here the opposite
    is wanted: this IS gated on everything the tick already gates, and riding
    the tick is what gets that for free.

    `pool` IS THIS PLAYER'S SHARE OF §4's STACKING MECHANISM. Passed in by
    `Engine` — ONE `ChannelPool`, shared with every other `Player` currently
    playing — so that a note-on here can see what a note-on on a DIFFERENT
    take, or a live hand, already holds. Omitted, a `Player` gets a private
    pool of its own and therefore never contends with anything: see the
    module header for why that keeps every pre-stacking test byte-for-byte
    unchanged.
    """

    def __init__(self, pool: ChannelPool | None = None) -> None:
        self._take: Take | None = None
        self._started_at: float | None = None
        self._next_index = 0
        self._pool = pool if pool is not None else ChannelPool()
        #: original recorded channel -> (the pool channel it currently
        #: rides, the note-on message that opened it), for exactly as long
        #: as a note is sounding on it. See `_remap`. The message is kept
        #: whole, not just its `.note`, so `stop()`/`play()` can synthesise
        #: an exact release for it — see the module header.
        self._active: dict[int, tuple[int, object]] = {}
        #: original recorded channels whose note-on the pool refused — so
        #: that note's own later release is swallowed too, rather than sent
        #: on a channel nothing reserved for it.
        self._dropped: set[int] = set()

    @property
    def playing(self) -> bool:
        return self._take is not None

    def play(self, driver, take: Take, now: float) -> None:
        """Start playing `take` from its beginning. Stripped again here —
        see the module header — so a caller cannot forget to.

        SILENCES AND RELEASES WHATEVER THIS PLAYER STILL HELD FIRST.
        Restarting a take that was already mid-playback (the transport's
        own PLAY button, pressed again) must not leave a note stuck on the
        real instrument, nor its old reservations stranded in the shared
        pool, under the new play-through's own, fresh bookkeeping. `driver`
        is asked for exactly the same reason `pump()` already takes one —
        see `_silence_active` and the module header.
        """
        self._silence_active(driver)
        self._pool.release_all(self)
        self._active = {}
        self._dropped = set()
        self._take = strip_forbidden(take)
        self._started_at = now
        self._next_index = 0

    def stop(self, driver) -> None:
        """Stop: silence whatever this player still had sounding, then free
        every channel it held.

        See the module header, "STOPPING (OR RESTARTING) A TAKE MID-NOTE
        SENDS A CLEANUP NOTE-OFF" — `_silence_active` is what does it, gated
        on `driver.silent` exactly like `pump()`, and it runs BEFORE the
        pool is released so a live hand or another take is never handed a
        channel this call is about to (try to) silence a note on.
        """
        self._silence_active(driver)
        self._pool.release_all(self)
        self._active = {}
        self._dropped = set()
        self._take = None
        self._started_at = None
        self._next_index = 0

    def _silence_active(self, driver) -> None:
        """Send one synthesised release for every note this player still
        has sounding — `_active`'s own entries, and only this player's own
        (never a live hand's or a different `Player`'s, matching
        `ChannelPool.release_all`'s identical scoping one call below).

        Built as `.copy(channel=allocated, velocity=0)` off the ORIGINAL
        note-on message — a `note_on` with `velocity == 0`, MIDI's own
        running-status release spelling, which `_is_note_off` already
        recognises as a valid release. NOT `.copy(type="note_off", ...)`:
        mido's `Message.copy()` refuses to change `type` ("copy must be
        same message type", confirmed against the version this project
        pins), so there is no other way to build one from a stored note-on.

        GATED ON `driver.silent`, EXACTLY LIKE `pump()`. A refusal here is
        silent and final — not retried, not queued — matching every other
        outbound path in this file: the gate being shut means a recall is
        underway, and that recall's own ALL-SOUND-OFF is what covers the
        note this call could not reach (`docs/TRAPS_INSTRUMENT.md`).
        """
        if not self._active:
            return
        if driver.silent:
            return
        cleanup = [note_on.copy(channel=allocated, velocity=0)
                   for allocated, note_on in self._active.values()]
        driver.send(cleanup)

    def position(self, now: float) -> float:
        """How far into the take playback has reached. 0.0 while idle."""
        if self._started_at is None:
            return 0.0
        return now - self._started_at

    def pump(self, driver, now: float, live_channels=frozenset()) -> int:
        """Send everything due by `now`. Returns how many messages actually
        reached `driver.send` — fewer than the number of events processed
        whenever `_remap` drops a note-on the pool could not satisfy.

        `live_channels` is the CURRENT set of channels a live hand occupies
        (`Voice.channel` off `Keyboard.voices()`), asked fresh on every call
        — see `ChannelPool`'s own header for why it is never cached here.

        AN EMPTY TAKE STOPS REGARDLESS OF THE GATE. Checked before
        `driver.silent`, deliberately: a take with nothing in it (recorded and
        immediately stopped) must not sit reporting "playing" for as long as
        the gate happens to stay shut — there is nothing waiting to be sent,
        so there is nothing the gate is protecting.

        REFUSES TO SEND WHILE `driver.silent` — the whole of `RecallGate` and
        `OutboundHold` both, never the proxy's `honour_hold=False` exemption.
        See the module header. Nothing is skipped or dropped when this
        refuses: `self._next_index` is untouched, so the next `pump()` that
        finds the gate open sends everything that fell due meanwhile, in
        order, in one call.
        """
        if self._take is None:
            return 0
        events = self._take.events
        if not events:
            self.stop(driver)
            return 0
        if driver.silent:
            return 0
        elapsed = now - self._started_at
        sent = 0
        while self._next_index < len(events):
            message, offset = events[self._next_index]
            if offset > elapsed:
                break
            outgoing = self._remap(message, live_channels)
            if outgoing is not None:
                sent += driver.send([outgoing])
            self._next_index += 1
        if self._next_index >= len(events):
            self.stop(driver)              # silences any note the take left held
        return sent

    # ── §4's remap, at note-on time ──────────────────────────────────────

    def _remap(self, message, live_channels):
        """Rewrite `message` onto its pool channel, or refuse to send it at
        all. See the module header, "STACKING", for the policy this
        implements and the two it deliberately does not.

        Returns the message to send — the SAME object, unchanged, whenever
        the allocated channel equals the recorded one (the common case; see
        the module header on why that is almost always true) — or `None` if
        this message must not go out: either its own note-on found the pool
        exhausted, or it belongs to a note whose note-on already did.
        """
        original = getattr(message, "channel", None)
        if original not in _MEMBER_CHANNEL_SET:
            return message                       # not ours to remap at all

        if _is_note_on(message):
            # A note-on always starts a FRESH occupancy of this original
            # channel within this take, superseding whatever was mapped
            # before it — `keyboard.py`'s own reading of the identical
            # ambiguity ("the same key struck twice before the first release
            # is a repeat"). Releasing first is what lets an immediate
            # reallocation hand the SAME pool channel straight back when
            # nothing else wants it, rather than treating a retrigger as a
            # collision with itself.
            self._release_original(original)
            allocated = self._pool.allocate(original, live_channels, self)
            if allocated is None:
                self._dropped.add(original)
                log.warning(
                    "looper: channel pool exhausted — dropping note-on "
                    "ch%d note %s", original + 1,
                    getattr(message, "note", "?"))
                return None
            self._active[original] = (allocated, message)
            self._dropped.discard(original)
            return message if allocated == original else message.copy(channel=allocated)

        if _is_note_off(message):
            if original in self._dropped:
                # THE DROPPED NOTE'S OWN RELEASE MUST NOT BE SENT ORPHANED —
                # nothing is sounding on any channel for it to release.
                self._dropped.discard(original)
                return None
            entry = self._active.pop(original, None)
            if entry is None:
                # No note-on was ever tracked for this original channel
                # within this take — most likely a take that began
                # recording mid-note. Forwarded on its own channel,
                # unreserved: there is nothing here to release, and this is
                # exactly today's (pre-pool) behaviour for the same case.
                return message
            allocated, _note_on = entry
            self._pool.release(allocated)
            return message if allocated == original else message.copy(channel=allocated)

        # Expression — bend, pressure, slide, poly touch — rides whatever
        # this original channel is CURRENTLY mapped to for this take.
        if original in self._dropped:
            return None
        entry = self._active.get(original)
        if entry is None:
            # No note is active on this channel for this take right now —
            # either this message precedes the take's own first note-on on
            # it (measured: real captures begin mid-gesture) or follows its
            # last release. See the module header, "PRE-NOTE EXPRESSION":
            # forwarded on its ORIGINAL channel, unreserved, matching
            # pre-pool behaviour exactly.
            return message
        allocated, _note_on = entry
        return message if allocated == original else message.copy(channel=allocated)

    def _release_original(self, original: int) -> None:
        """Free whatever this take's `original` channel currently holds in
        the shared pool, if anything — the implicit release a retrigger (a
        second note-on with no note-off between) performs on its own
        predecessor. A no-op when nothing was active.

        NO CLEANUP NOTE-OFF IS SENT HERE — deliberately, unlike `stop()`/
        `play()`'s own `_silence_active`. A retrigger is a NEW note-on for
        the SAME original channel arriving with no note-off between (see
        the caller, `_remap`'s note-on branch): the instrument reads a
        second note-on as restarting the voice, not as a stuck note left
        behind, so nothing here needs silencing — only the pool's own
        bookkeeping does.
        """
        entry = self._active.pop(original, None)
        if entry is not None:
            allocated, _note_on = entry
            self._pool.release(allocated)
        self._dropped.discard(original)
