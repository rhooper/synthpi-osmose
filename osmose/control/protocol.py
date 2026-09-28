################################################################################
# protocol.py — line-delimited JSON, the verb table, and the handshake.
#
# PURE, AND THAT IS THE WHOLE REASON THIS PACKAGE EXISTS. There is no Qt here,
# no `osmose.wire`, no `osmose.core` — `tests/test_layering.py` refuses all
# three — so every rule in this file is testable with two strings and no
# display. What the verbs actually REACH lives in `osmose/qt/control.py`, which
# is handed the ring, the engine and the idle policy as objects.
#
# ─── ONE JSON OBJECT PER LINE, IN BOTH DIRECTIONS ────────────────────────────
#
# Justified by measurement rather than taste, and the measurement is in §3 of
# the design: a whole configuration dump is ~620 MIDI messages, which as JSON
# with a byte array each is roughly 37 KB, delivered over a unix socket in well
# under a millisecond. `time_ring.py` puts a ring append at 0.585 us and a
# 50-message read at 0.099 ms. NOTHING IN THIS PROTOCOL IS WITHIN TWO ORDERS OF
# MAGNITUDE of a rate where framing overhead is the cost — so the simplest
# framing a human can drive with `nc` wins, and a length prefix would be paying
# for something nobody can measure.
#
# ─── EVERY REPLY CARRIES THE `id` IT ANSWERS; UNSOLICITED TRAFFIC NEVER DOES ──
#
# That is the ONLY thing telling a reply from an event, and it has to be,
# because `log.follow` puts lines on the same socket a request is waiting on. A
# client matching replies by arrival order works perfectly until the first
# followed line lands between a request and its answer — which is to say, until
# the first interesting moment.
#
# ─── THE VERB TABLE IS DATA ──────────────────────────────────────────────────
#
# `VERBS` below states every verb's arguments, their types and their defaults,
# and NOTHING here can execute one. `osmose/qt/control.py` holds a handler per
# name and `tests/test_control_protocol.py` asserts the two sets are equal, so
# a verb declared and not implemented — or implemented and undeclared — fails
# the suite rather than answering `no such verb` to somebody holding the
# documentation. It is the same shape as `wiring.py`'s `_HANDLERS`/`IGNORED`
# pair and for the same reason: forgetting is the failure mode being removed.
#
# `view.*` IS A NAMED SET AND NEVER "invoke any slot by objectName". A generic
# invoker is an unbounded surface no test can sweep, and the press sweep is
# this project's whole evidence that a control works — see §5 of the design.
################################################################################

import json
import time
from dataclasses import dataclass, field

#: Bumped when a client that understood the old shape would misread the new
#: one. `status` and `hello` both report it, so a client can refuse loudly
#: rather than guess.
PROTOCOL_VERSION = 1

#: The owner's three contention modes, chosen at the handshake. `share` is
#: FIRST because it is the default and the no-op: a client that says nothing
#: about the instrument changes nothing about it.
MODES = ("share", "yield", "offline")
DEFAULT_MODE = MODES[0]

#: The two modes only one connection may hold at a time. Written as a set
#: derived from `MODES` rather than as a second list, so a fourth mode has to
#: decide which side it is on here rather than defaulting to "shareable".
EXCLUSIVE = frozenset(MODES[1:])

#: How long a single request line may be before the connection is dropped.
#: A ceiling rather than a budget: nothing this protocol accepts is anywhere
#: near it, and a peer sending a megabyte with no newline in it is either
#: broken or hostile. Applied by `LineReader`, which is the only thing that
#: sees bytes.
MAX_LINE = 64 * 1024


# ── Errors, as codes a client can branch on ──────────────────────────────────
#
# THE CODE IS THE STABLE PART AND THE SENTENCE IS NOT. A client matching on
# prose is a client that breaks when the prose improves, so `error` is one of
# these short strings and `detail` carries whatever a person needs.

#: verb -> not in the table.
UNKNOWN_VERB = "unknown verb"
#: The line was not JSON, or was not an object, or had no `cmd`.
BAD_REQUEST = "bad request"
#: An argument was missing, of the wrong type, or outside its choices.
BAD_ARGUMENT = "bad argument"
#: Anything but `hello` arrived before the handshake succeeded.
NEEDS_HELLO = "handshake required"
#: A TCP client's token was absent or wrong. NEVER says which.
BAD_TOKEN = "bad token"
#: `yield`/`offline` asked for while somebody else holds it. THE REFUSAL
#: CARRIES THE HOLDER, structured as well as in prose — see `held_by`.
INSTRUMENT_HELD = "instrument held"
#: The verb is right and the thing it reaches is not there — no ring under
#: `--ring-mb 0`, no idle policy, no window.
UNAVAILABLE = "unavailable"
#: The verb reached its object and the object said no.
REFUSED = "refused"


class Refused(Exception):
    """A request that cannot be answered, carrying the code and the sentence.

    Raised by everything in this file that inspects a request, and caught in
    one place by the server, which turns it into `{"ok": false, ...}`. An
    exception rather than a return value because the alternative is every
    argument check returning a union that four call sites have to unpack.

    `reply` IS FOR A REFUSAL THAT CARRIES MORE THAN A SENTENCE — today that is
    `instrument held` and its `holder` field, and it is an attribute rather
    than a fourth positional argument because the whole point of `held_by` is
    that the structure is composed where the FACT is known. A refusal built
    from a code and a string cannot invent a holder.
    """

    def __init__(self, error: str, detail: str = "", reply: dict | None = None
                 ) -> None:
        super().__init__(detail or error)
        self.error = error
        self.detail = detail
        self.reply = reply


# ── Framing ──────────────────────────────────────────────────────────────────


def encode(payload: dict) -> bytes:
    """One object as one line of UTF-8, newline included.

    `separators` is pinned so a reply is compact — not for the bytes, which do
    not matter here, but so a line stays readable at a terminal running `nc`,
    which is the debugging story this framing was chosen for.
    """
    return (json.dumps(payload, separators=(",", ":"), ensure_ascii=False)
            + "\n").encode("utf-8")


class LineReader:
    """Bytes in, whole lines out. The only thing in this package that buffers.

    A SOCKET DOES NOT DELIVER LINES. `readAll()` on a `QLocalSocket` hands back
    whatever arrived, which may be half a request or three of them, and a
    server that assumed one read was one request would work perfectly against
    every hand-typed test and fail against a client that writes fast.

    `MAX_LINE` is enforced on the BUFFER and not on a completed line, because a
    peer that never sends a newline is exactly the case a completed-line check
    cannot see.
    """

    def __init__(self, limit: int = MAX_LINE) -> None:
        self._buf = bytearray()
        self._limit = limit

    def feed(self, chunk: bytes) -> list[str]:
        """Append, and return every complete line now available.

        Raises `Refused(BAD_REQUEST)` when the buffer passes the ceiling with
        no newline in it — the server's answer to which is to say so and close,
        because there is no way to resynchronise a stream framed by newlines
        once one is missing.
        """
        self._buf.extend(chunk)
        lines: list[str] = []
        while True:
            cut = self._buf.find(b"\n")
            if cut < 0:
                break
            raw = bytes(self._buf[:cut])
            del self._buf[:cut + 1]
            lines.append(raw.decode("utf-8", errors="replace").strip())
        if len(self._buf) > self._limit:
            self._buf.clear()
            raise Refused(BAD_REQUEST,
                          "a line longer than %d bytes with no newline in it"
                          % self._limit)
        return [line for line in lines if line]

    @property
    def pending(self) -> int:
        """How many bytes are held for a line that has not finished."""
        return len(self._buf)


def success(request_id, **fields) -> dict:
    """A reply. `id` echoes, ALWAYS — see the file header."""
    reply = {"ok": True}
    reply.update(fields)
    if request_id is not None:
        reply["id"] = request_id
    return reply


def failure(request_id, error: str, detail: str = "", **extra) -> dict:
    """A refusal. `extra` is for a refusal a client may want to ACT on.

    Only `instrument held` uses it today, and it is the reason `failure` takes
    anything beyond a sentence: §3 requires the refusal to name the holder and
    when it connected, and a prose-only field cannot be acted on — a client
    that wanted to say *"retry when they let go"* would have to parse English.
    So the sentence and the structure are BOTH sent and neither is derived
    from the other at the far end.
    """
    reply: dict = {"ok": False, "error": error}
    if detail:
        reply["detail"] = detail
    reply.update(extra)
    if request_id is not None:
        reply["id"] = request_id
    return reply


def held_by(request_id, holder, stamp: str) -> dict:
    """The one refusal with a structured field: who has the instrument.

    A REFUSAL THAT DOES NOT SAY WHO IS HOLDING THE THING IS AN INVITATION TO
    GUESS, and the guess on a one-user appliance is "it must be stuck" —
    followed by a restart of the app that was working perfectly. Both forms go
    out: `detail` for a person reading a terminal, `holder` for a client that
    wants to wait, name the other session, or offer to take over.

    `stamp` is a wall-clock time of day, made by the caller. The panel's own
    log carries time of day only and this is meant to be compared against it
    by eye — see CLAUDE.md's logging section for why there is no date.
    """
    return failure(
        request_id, INSTRUMENT_HELD,
        "held by `%s` in %s since %s" % (holder.client or "anonymous",
                                         holder.mode, stamp),
        holder={"client": holder.client or "anonymous",
                "mode": holder.mode, "since": stamp})


def event(kind: str, **fields) -> dict:
    """Unsolicited traffic. NO `id`, and that is the whole contract."""
    payload = {"event": kind}
    payload.update(fields)
    return payload


# ── The verb table ───────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Arg:
    """One argument of one verb.

    `choices` is checked HERE rather than at the handler, so a refusal names
    what was available — the same argument `resolve_saver_order` makes about
    an error that says only "bad piece" while the list is six words long.
    """

    name: str
    kind: type = str
    required: bool = False
    default: object = None
    choices: tuple = ()
    lo: int | None = None
    hi: int | None = None

    def take(self, payload: dict):
        if self.name not in payload or payload[self.name] is None:
            if self.required:
                raise Refused(BAD_ARGUMENT,
                              "%r needs %r" % (payload.get("cmd"), self.name))
            return self.default
        value = payload[self.name]
        # `bool` BEFORE `int`, because in Python a bool IS an int and every
        # `isinstance(True, int)` in the world answers True. A `view.page`
        # given `true` would otherwise be accepted as a page number.
        if self.kind is int and isinstance(value, bool):
            raise Refused(BAD_ARGUMENT,
                          "%s must be a number, not a boolean" % self.name)
        if not isinstance(value, self.kind):
            raise Refused(BAD_ARGUMENT,
                          "%s must be %s" % (self.name, self.kind.__name__))
        if self.choices and value not in self.choices:
            raise Refused(BAD_ARGUMENT,
                          "%s must be one of: %s" % (self.name,
                                                     ", ".join(self.choices)))
        if self.kind is int:
            if self.lo is not None and value < self.lo:
                raise Refused(BAD_ARGUMENT,
                              "%s must be at least %d" % (self.name, self.lo))
            if self.hi is not None and value > self.hi:
                raise Refused(BAD_ARGUMENT,
                              "%s must be at most %d" % (self.name, self.hi))
        return value


@dataclass(frozen=True)
class Verb:
    """A name, its arguments, and one line saying what it does.

    `summary` is not decoration: `status` reports the table, so a client with
    no documentation can ask the socket what it can say. That is also what
    makes the table worth being data.
    """

    name: str
    summary: str
    args: tuple[Arg, ...] = ()
    #: `hello` is the only verb served before the handshake. Written per-verb
    #: rather than as `name != "hello"` so that a second pre-handshake verb —
    #: a version probe, say — is a field rather than a special case.
    greeted: bool = True

    #: Never an argument, and never a typo either — every request may carry
    #: them and no verb declares them.
    ENVELOPE = frozenset({"id", "cmd"})

    def parse(self, payload: dict) -> dict:
        """This verb's arguments, refusing anything it does not take.

        ─── A FIELD NOBODY DECLARED IS A TYPO, AND SILENCE IS THE WORST
        ANSWER TO ONE ───────────────────────────────────────────────────────

        `{"cmd": "log.tail", "cout": 40}` used to return fifty lines and say
        nothing: `cout` was ignored and `count` fell back to its default. The
        caller gets a plausible answer to a question it did not ask, which is
        the failure mode this whole table exists to avoid — it is the same
        argument `Arg.choices` makes, that a refusal naming what was available
        beats a wrong answer nobody can see.

        The cost is forward compatibility: a newer client sending a field an
        older server has never heard of is refused rather than tolerated. On a
        single-user appliance where both ends deploy together that trade is
        the right way round, and `status` reports the verb table precisely so
        a client can ask what this server takes instead of guessing.

        **This was found by the published schema.** `docs/api/` declared
        `additionalProperties: false` and `tests/test_api_schema.py` asserted
        the server agreed. It did not. The document was the thing that was
        right.
        """
        unknown = sorted(set(payload) - self.ENVELOPE
                         - {arg.name for arg in self.args})
        if unknown:
            takes = ", ".join(arg.name for arg in self.args) or "no arguments"
            raise Refused(BAD_ARGUMENT,
                          "%s does not take %s; it takes %s"
                          % (self.name, ", ".join(repr(u) for u in unknown),
                             takes))
        return {arg.name: arg.take(payload) for arg in self.args}


#: How many log lines `log.tail` will hand back at most, and the ceiling on
#: `log.follow`'s optional backlog. `osmose/log.py` keeps 1,000 and there is no
#: reason to refuse to say all of them.
MAX_TAIL = 1000

#: ...and the same for the MIDI ring, whose rate is the design problem
#: (`models/wire.py`: ~450 messages a second while somebody plays). 2,000
#: decoded events is about four seconds of the worst traffic this instrument
#: produces and about 200 KB of JSON — comfortably inside the per-client buffer
#: bound, which is what makes it safe to allow at all.
MAX_WIRE_TAIL = 2000

# ── THE ARGUMENT NAMES ARE THE SPECIFICATION, settled 2026-08-05 ─────────────
#
# §5 of the design writes `log.tail N` and `view.page NAME` and never says what
# the arguments are CALLED, which is exactly the kind of gap where two honest
# readings do not interoperate — the client agent found seven of them and the
# owner settled all seven. The table below IS that settlement, and the names
# are not free to drift:
#
#     saver.start  piece    (optional; absent means "whatever is next")
#     log.tail     count
#     wire.tail    count    ...`count` in BOTH, because two tail verbs that
#     wire.since   seq         disagreed with each other would be the worst
#     wire.dump    format       possible place to save two characters
#     view.page    page
#     view.global  pane     (added 2026-08-06 with GlobalView itself, the
#                            same naming discipline: settled here, not left
#                            to the first client that had to guess. Its own
#                            value set has moved several times since, as
#                            screens merged and split — RELEASES.md has the
#                            day-by-day account; this table states only what
#                            is current: diagnostics/patch/device, all three
#                            reaching `InfoView` through the identical code
#                            path.)
#     view.matrix  mode     (added 2026-08-06 the same day CONFIG and
#                            FORMULAS left `view.global`'s own `pane` — the
#                            grid's `points` page has no verb of its own for
#                            "which of its corner-toggle states is up," and
#                            without one the socket could reach GRID through
#                            `view.page points` + nothing, but never the two
#                            panes that used to answer to `pane`.)
#
# `hello` IS AN ORDINARY REQUEST and carries an `id` like any other. §3's
# example omitted it and contradicted its own rule two lines up: the ABSENCE
# of an id is how an event is told from a reply, so a hello reply with no id
# is indistinguishable from an event by the stated rule.
VERBS: dict[str, Verb] = {
    verb.name: verb for verb in (
        Verb("hello",
             "identify, authenticate on TCP, and claim an instrument mode",
             (Arg("token"), Arg("client"),
              Arg("instrument", choices=MODES, default=DEFAULT_MODE)),
             greeted=False),
        Verb("bye", "close this connection, releasing whatever it holds"),
        Verb("status", "version, firmware, preset, clients and the verb table"),

        Verb("saver.list", "every screensaver piece, in the QML's own order"),
        Verb("saver.start", "screensave now, optionally on a named piece",
             (Arg("piece"),)),
        Verb("saver.stop", "wake the panel"),

        Verb("midi.pause", "stop sending to the instrument — this is `yield`"),
        Verb("midi.resume", "send again, releasing what was queued"),
        Verb("midi.subscribe",
             "stream every MIDI message crossing either port, as "
             "`{\"event\":\"midi\",...}` — claims yield as a side effect, "
             "same as midi.pause",
             (Arg("on", bool, default=True),)),
        Verb("midi.unsubscribe", "stop the stream midi.subscribe started"),
        Verb("midi.send",
             "a BATCH of messages to the instrument, through the same gate "
             "a local transport already goes through — never a bypass",
             (Arg("port", choices=("haken", "play"), default="haken"),
              Arg("messages", list, required=True))),

        Verb("view.page", "go to a page, by the id the parameter map declares",
             (Arg("page", required=True),)),
        Verb("view.global",
             "open INFO (labelled SYSTEM on screen) on one of its three "
             "tabs (diagnostics/patch/device)",
             (Arg("pane", required=True),)),
        Verb("view.matrix",
             "on the MATRIX page (`points`), select which of the corner "
             "toggle's states is showing: grid/config/formulas",
             (Arg("mode", required=True,
                  choices=("grid", "config", "formulas")),)),
        Verb("view.close", "shut every modal"),

        Verb("log.tail", "the last N log lines, newest LAST",
             (Arg("count", int, default=50, lo=1, hi=MAX_TAIL),)),
        Verb("log.follow",
             "send every log line as it happens, as `{\"event\":\"log\"}`",
             (Arg("on", bool, default=True),
              Arg("backlog", int, default=0, lo=0, hi=MAX_TAIL))),

        Verb("wire.tail", "the last N MIDI messages, decoded, newest LAST",
             (Arg("count", int, default=50, lo=1, hi=MAX_WIRE_TAIL),)),
        Verb("wire.since", "every MIDI message after a sequence number",
             (Arg("seq", int, required=True, lo=0),
              Arg("limit", int, default=200, lo=1, hi=MAX_WIRE_TAIL))),
        Verb("wire.stats", "what the MIDI ring holds, and how much went past"),
        Verb("wire.dump", "write the ring out; returns the path it wrote",
             (Arg("format", choices=("midi", "json"), default="midi"),
              Arg("port"),)),
    )
}


def verb_names() -> tuple[str, ...]:
    """Every verb, sorted. What `status` reports and what the layering test
    for the handler table compares against."""
    return tuple(sorted(VERBS))


@dataclass
class Request:
    """One parsed line: what was asked, with what, and under which id."""

    id: object
    cmd: str
    args: dict = field(default_factory=dict)


def interpret(line: str) -> Request:
    """One line of JSON into a `Request`, or `Refused` saying why not.

    THE `id` IS TAKEN BEFORE ANYTHING ELSE IS CHECKED, and that is deliberate:
    a client that sent `{"id": 7, "cmd": "nonsense"}` must get its 7 back, or
    it has an outstanding request it can never retire. Only a line that is not
    an object at all answers with no id, because there was nowhere to read one
    from.
    """
    try:
        payload = json.loads(line)
    except ValueError as exc:
        raise Refused(BAD_REQUEST, "not JSON: %s" % exc) from exc
    if not isinstance(payload, dict):
        raise Refused(BAD_REQUEST, "each line must be a JSON object")
    request_id = payload.get("id")
    cmd = payload.get("cmd")
    if not isinstance(cmd, str) or not cmd:
        raise Refused(BAD_REQUEST, "no `cmd` in that object")
    verb = VERBS.get(cmd)
    if verb is None:
        raise Refused(UNKNOWN_VERB,
                      "%r is not a verb here; `status` lists them" % cmd)
    return Request(id=request_id, cmd=cmd, args=verb.parse(payload))


# ── The handshake, as a state machine with no I/O in it ──────────────────────


@dataclass
class Session:
    """One connection's own state: who it says it is, and what it holds.

    THE MODE IS A PROPERTY OF A CONNECTION and not of the build, which is the
    owner's answer to the contention question and the better shape — see §0 of
    the design. It follows that dropping the connection releases it, and that
    is what makes a client that crashes mid-`offline` not leave the panel
    frozen for ever.
    """

    #: How the peer reached us — `unix` or `HOST:PORT`. Reported to every
    #: other client, so a refusal can name who is holding the thing.
    peer: str = "unix"
    #: TCP asks for a token; the unix socket never does, because reaching it
    #: already required being the app's own user.
    needs_token: bool = False
    greeted: bool = False
    client: str = ""
    mode: str = DEFAULT_MODE
    #: Wall clock, for the panel's "since when". Set by the server, which is
    #: the thing that has a clock.
    since: float = 0.0
    #: Is this connection subscribed to the log, and from which seq.
    following: bool = False
    follow_seq: int = 0
    #: The same pair, for `midi.subscribe` — a SEPARATE cursor, because a
    #: client can follow the log and the wire at once and `follow_seq` is
    #: already spoken for by the log. See docs/superpowers/specs/archive/2026-08-05-
    #: midi-proxy-design.md §3.
    midi_following: bool = False
    midi_follow_seq: int = 0

    def stamp(self) -> str:
        """`since` as a time of day, which is what the spec's own example
        shows and what a person can act on.

        THE FORMATTING USED TO BE IN TWO PLACES AND ONLY ONE OF THEM DID IT.
        The mode refusal built a `%H:%M:%S` string by hand while `describe`
        handed out the raw epoch float, so `status` printed
        `"since": 1785952529.657851` on the same connection the refusal
        described as `since 14:02:11`. One spelling, here, and both callers
        take it.
        """
        return time.strftime("%H:%M:%S", time.localtime(self.since))

    def describe(self) -> dict:
        """This connection as the panel and `status` both show it."""
        return {"client": self.client or "anonymous", "peer": self.peer,
                "instrument": self.mode, "since": self.stamp()}

    def check_greeted(self, cmd: str) -> None:
        """Refuse anything but `hello` until the handshake has succeeded."""
        if self.greeted or not VERBS[cmd].greeted:
            return
        raise Refused(NEEDS_HELLO,
                      "send `hello` first; %r is not served before it" % cmd)

    def authenticate(self, given, expected, compare) -> None:
        """The token check, with the comparison HANDED IN.

        `compare` is `auth.matches`, passed rather than imported so that this
        module has no opinion about how a secret is compared and the one place
        that does is the one place a test has to read. It is
        `hmac.compare_digest`: a token checked with `==` leaks its prefix by
        timing, and this one guards an instrument on a LAN.

        A MISSING TOKEN AND A WRONG ONE ANSWER IDENTICALLY. Saying which would
        tell an unauthenticated peer whether the app has a token file at all.
        """
        if not self.needs_token:
            return
        if not compare(given, expected):
            raise Refused(BAD_TOKEN,
                          "this listener needs the token from the app's "
                          "token file")
