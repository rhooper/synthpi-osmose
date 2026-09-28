################################################################################
# canary.py — is the no-op still a no-op on THIS instrument?
#
# ─── WHY THIS FILE EXISTS ────────────────────────────────────────────────────
#
# The whole cheap tier of the idle poll rests on one measured fact: a channel-2
# delta of 64 is a NO-OP, and the device answers with the parameter's absolute
# value on channel 1. Measured 2026-07-31, 25 of 25 parameters, checked against
# dumps taken either side. It is a good measurement and it is narrower than what
# is built on it — one unit, one firmware, one day, 25 values at rest.
#
# CONSIDER THE FAILURE IT WOULD BE IF THAT STOPPED BEING TRUE. Its neighbour in
# the encoding is destructive: a delta of 0 is a WRITE, and it was measured
# moving EQ tilt from 64 to 0. If a firmware update, or a different unit, or a
# different `usb haken mode` ever makes 64 mean +64 instead of nothing, then a
# sweep is not a read at all — it is twenty-five writes every ten seconds, while
# nobody is touching anything, with no gesture to correlate them with. It
# presents as "the macros drift". That is not a bug report anybody can act on,
# and it is precisely the shape of failure this project keeps having to write
# down: silent, plausible, and discovered weeks later.
#
# So the convention is CHECKED rather than assumed, once per connection, and it
# FAILS CLOSED — reads are off until the check passes, not on until it fails.
#
# ─── THE CHECK ───────────────────────────────────────────────────────────────
#
# Read one parameter three times and require all three echoes to agree with each
# other AND with the dump that seeded the surface.
#
# BOTH HALVES ARE LOAD-BEARING, and the second is the one that is easy to leave
# out. If the delta were interpreted as +64, the first read would saturate the
# value at 127 and the second and third would agree with each other perfectly —
# so "the echoes agree" alone passes a device that is being written to on every
# read. Comparing against a value the device stated BEFORE any read went out is
# what catches it. Three rather than two because a single pair could agree by
# arithmetic accident at an endpoint; three reads of a parameter that is really
# moving cannot all land on the same number unless it is pinned there, and the
# dump comparison catches that case.
#
# THE CHECK IS NOT A POLL AND ITS ANSWERS ARE NOT PUBLISHED. When it passes, the
# echo agrees with the dump the surface was already seeded from, so publishing
# would be a no-op. When it fails, the value on the panel would be the damage
# the probe itself did, drawn as though it were the preset's. The engine puts
# the baseline back instead.
#
# ─── WHY IT IS PURE ──────────────────────────────────────────────────────────
#
# No clock, no I/O, no Qt: the engine decides when to read and hands the echoes
# in. That is what lets the whole check run in a test at fake time, including
# the case that matters — the one where the "no-op" moves the value.
################################################################################

from enum import Enum


class Trust(Enum):
    """What the check has established about this connection."""

    #: Nothing yet. Reads are NOT allowed — the check has to earn them.
    UNKNOWN = "unknown"
    #: Three echoes agreed with each other and with the dump.
    PROVEN = "proven"
    #: An echo disagreed with the value the device had just stated. The "no-op"
    #: moved something, and reads are off for the session.
    MOVED = "moved"
    #: Nothing answered. The echo mechanism is not available on this connection
    #: — a different `usb haken mode`, a different unit, a different firmware —
    #: so reads are off for the session.
    SILENT = "silent"

    def __str__(self) -> str:
        return self.value


class ReadCanary:
    """Three reads of one parameter, checked against the dump behind them."""

    #: Agreeing echoes required. See the header for why three and not two.
    NEEDED = 3
    #: Reads it may spend getting them. The margin is for an echo lost to a
    #: burst that opened between the read and the answer — which is a
    #: coincidence rather than evidence, and should not condemn the session on
    #: its own. Running out IS evidence: on a healthy connection every one of 25
    #: reads answered inside half a second.
    ATTEMPTS = 6

    def __init__(self) -> None:
        self.trust = Trust.UNKNOWN
        #: The parameter under test, chosen by the engine from a dump that
        #: actually mentions it, and the value that dump gave.
        self.param_id: str | None = None
        self.baseline: int | None = None
        #: WHICH INSTRUMENT THE ANSWER IS ABOUT — "firmware 10.52, Osmose",
        #: taken from the same dump the baseline came from.
        #:
        #: The header of this file says the measurement behind the whole cheap
        #: tier is "one unit, one firmware, one day". Two of those three were
        #: unrecordable until 2026-08-02, because the device answers no
        #: discovery request and nobody had noticed it volunteers the answer in
        #: every dump anyway. Now the verdict names them, so a log line from
        #: some future session is evidence about a stated firmware rather than
        #: about whatever was on the instrument at the time.
        #:
        #: IT CHANGES NOTHING ABOUT THE TRUST. This is recorded and reported
        #: and never tested against — the check fails closed on what the device
        #: DOES, not on what it says it is, and a firmware allowlist would turn
        #: an unknown version into a refusal to read where today it is a
        #: measurement. Empty when the dump did not state it, which is normal
        #: for an announcement and impossible for a config dump.
        self.firmware: str = ""
        self.echoes: list[int] = []
        self.attempts = 0
        #: The last echo that disagreed, for the log and for the restore.
        self.moved_to: int | None = None

    # ── State the engine reads ───────────────────────────────────────────

    @property
    def settled(self) -> bool:
        """Whether the question has been answered, either way."""
        return self.trust is not Trust.UNKNOWN

    @property
    def passed(self) -> bool:
        return self.trust is Trust.PROVEN

    @property
    def failed(self) -> bool:
        return self.trust in (Trust.MOVED, Trust.SILENT)

    @property
    def started(self) -> bool:
        return self.param_id is not None

    @property
    def spent(self) -> bool:
        return self.attempts >= self.ATTEMPTS

    # ── Driving it ───────────────────────────────────────────────────────

    def watch(self, param_id: str, baseline: int, firmware: str = "") -> None:
        """Name the parameter and the value the device just stated for it.

        Called once, with a value read off a dump — never off the surface's own
        picture, which is a mixture of what the device said and what we sent.

        `firmware` comes off THE SAME DUMP as the baseline, which is what makes
        it evidence rather than decoration: the value being checked and the
        instrument the check is about are then provably one statement, and
        cannot drift apart across a replug.
        """
        self.param_id = param_id
        self.baseline = baseline
        self.firmware = firmware

    def sent(self) -> None:
        """One read has gone out."""
        self.attempts += 1

    def echo(self, value: int) -> Trust:
        """One echo came back. Returns the trust AFTER it."""
        if self.settled:
            return self.trust
        self.echoes.append(value)
        if value != self.baseline:
            # The strong signal, and the whole reason for the file. Something
            # moved between the dump and the echo, and the only thing that
            # happened in between was a message this app sent.
            self.moved_to = value
            self.trust = Trust.MOVED
        elif len(self.echoes) >= self.NEEDED:
            self.trust = Trust.PROVEN
        return self.trust

    def missed(self) -> Trust:
        """A read went unanswered. Returns the trust AFTER it.

        FAILING CLOSED IS THE POINT. A device that does not answer is a device
        whose echo cannot be relied on, whatever the reason — and the cost of
        being wrong that way is a stale value for one dump period, where the
        cost of being wrong the other way is a surface that quietly edits the
        instrument.
        """
        if not self.settled and self.spent:
            self.trust = Trust.SILENT
        return self.trust

    # ── What to say about it ─────────────────────────────────────────────

    def _against(self) -> str:
        """" on firmware 10.52, Osmose", or nothing at all.

        WHAT MAKES THIS WORTH A LINE IN A LOG. The convention this file checks
        is one of several findings flagged "re-run after a firmware update",
        and until the device's own version could be read there was no way to
        know an update had happened — so a verdict from a past session said
        what the answer was without saying what it was an answer ABOUT. Named
        rather than left implicit, because the two failure modes are read
        wildly differently: "this instrument does not answer" is a fact about a
        unit, and "10.52 does not answer" is a fact about a firmware, and only
        the second is worth telling anybody else.
        """
        return f" on {self.firmware}" if self.firmware else ""

    def verdict(self) -> str:
        """One line, for the log. Said once per connection and never repeated."""
        if self.trust is Trust.PROVEN:
            return ("the channel-2 no-op is a read on this instrument%s "
                    "(%s echoed %d three times, matching the dump) — "
                    "the cheap value sweep is on"
                    % (self._against(), self.param_id, self.baseline))
        if self.trust is Trust.MOVED:
            return ("THE CHANNEL-2 NO-OP IS NOT A NO-OP ON THIS INSTRUMENT%s: "
                    "%s was %d in the dump and echoed %d after a read. Reading "
                    "would be writing, so the value sweep is DISABLED for this "
                    "session and the panel falls back to the full dump. Put "
                    "the delta convention back under test with "
                    "scripts/probe_relative.py"
                    % (self._against(), self.param_id, self.baseline,
                       self.moved_to))
        if self.trust is Trust.SILENT:
            return ("no channel-1 echo after %d reads of %s%s — this instrument "
                    "does not answer the channel-2 no-op, so the value sweep is "
                    "disabled for this session and the panel falls back to the "
                    "full dump. Check `usb haken mode` is `2/3 note & matrix`"
                    % (self.attempts, self.param_id, self._against()))
        return "the channel-2 read convention has not been checked yet"
