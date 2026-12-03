################################################################################
# idle.py — driving the idle machine from real input, and swallowing the tap.
#
# THE DECISION IS IN `core/idle.py` AND THIS IS THE HALF THAT CANNOT BE. The
# thresholds are three, five and ten MINUTES, so anything that had to wait them
# out would either not exist or not be run; `IdleMachine` takes the time as an
# argument and is exercised in microseconds. What is left here is the part that
# genuinely needs Qt: an event filter, a timer, and one model to publish to.
#
# ─── A TAP WHILE DIMMED OR SAVING ONLY WAKES ────────────────────────────────
#
# It must not also press whatever it landed on. You cannot aim at a control you
# cannot see, and the first thing under a waking finger on this surface is as
# likely to be a preset recall as anything else — a recall being, on this
# instrument, the one action everything else has to be gated around.
#
# That is why this is an event filter on the APPLICATION rather than a MouseArea
# in QML. A filter can CONSUME the event, and it sees touches that never reach
# an item at all. It swallows the WHOLE GESTURE, not just the press: consume the
# press alone and the release lands on a control that never saw the press, which
# on a `TapHandler` is not a tap but is on plenty of other things.
#
# ─── WHAT COUNTS AS ACTIVITY, AND WHY PLAYING IS HALF OF IT ─────────────────
#
# Touching the panel, and PLAYING. The second matters more than it sounds: play
# for ten minutes without reaching for the panel and a touch-only timer runs a
# screensaver over the controls for the sound under your hands.
#
# `activity_source` is any callable returning a number that only ever goes up.
# `Engine.keys_received` is that number, and it counts PERFORMANCE MESSAGES ON
# EITHER PORT — by message type and never by port, because which port the
# keyboard arrives on is a setting on the instrument (`usb haken mode`) and
# because the Haken port also carries ~650 dump messages every ten seconds, so
# a port-wide count there would mean the panel never dimmed at all.
#
# Polling a counter rather than taking a callback keeps this file ignorant of
# MIDI and the engine ignorant of screensavers; neither imports the other.
#
# ─── A HAND-STARTED SAVER RETURNS TO ITS PICKER, and the WAKE decides ────────
#
# Tapping a piece in the device menu starts that saver; waking it should put
# the menu back, so you can look at one and immediately try the next. But a
# saver can be woken TWO ways and only one of them means "I came back for the
# picker":
#
#   * a TOUCH — somebody at the panel, returning from a saver they chose.
#     The picker comes back.
#   * PLAYING — somebody picked up the instrument. A menu appearing over the
#     surface because they played a chord is a fault, not a feature.
#
# The distinction can only be made HERE: the event filter is the one thing
# that sees the touch, and `pump`'s counter read is the one thing that sees
# the playing. So `sleep_now` stages the intent (`_hand_started` — it IS the
# hand trigger, so a timed-out saver and `--saver-now` never stage it, and
# `NeverIdle`'s refusal covers it for free), ANY departure from `saver`
# consumes it, and only the event filter's wake speaks for a touch —
# `handSaverWokenByTouch`, which `app.py` routes to `InfoView`'s DEVICE tab
# through the same `ViewState.infoOpen`/`infoView` properties `activitySlot`
# sets (`DeviceView`, the screen this used to open directly, retired
# 2026-08-07 into a tab of `InfoView` — see `viewstate.INFO_VIEWS`'s own
# docstring). The wake is still swallowed as ever; the view is a
# CONSEQUENCE of the wake, not something the finger landed on.
#
# ─── ...AND A SAVER YOU SWIPED TO IS A SCREEN, so a touch does not wake it ───
#
# `ViewState.screen` (the ordinary display and three visualizers, a sideways
# swipe apart) puts the saver up by the same `sleep_now`. While it is up,
# touches are for IT — a swipe turns the screen, a tap goes back — so the
# filter lets them through, and `AppShell`'s gesture item answers them. A USB
# key still wakes, and any wake puts the screen back to 0 (`app.py`).
################################################################################

import time

from PySide6.QtCore import QEvent, QObject, Signal

from ..core.idle import AWAKE, SAVER, IdleMachine
from ..log import logger

log = logger("ui")

#: Everything that means somebody is there. Qt 6 nests these under `.Type`;
#: both spellings resolve in PySide6 and only the flat one exists in PySide2,
#: which is the same care `cursor.py` takes and for the same reason.
WAKING = {
    QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.MouseMove,
    QEvent.TouchBegin, QEvent.TouchUpdate, QEvent.TouchEnd,
    QEvent.Wheel,
    # A USB keyboard's key: somebody is there. It wakes and is NOT swallowed —
    # it is in neither GESTURE set, so a key typed at a dimmed panel lands.
    QEvent.KeyPress,
}
GESTURE_START = {QEvent.MouseButtonPress, QEvent.TouchBegin}
GESTURE_END = {QEvent.MouseButtonRelease, QEvent.TouchEnd}

#: How often the state is recomputed. One second is ample for thresholds
#: measured in minutes, and this runs for as long as the instrument is switched
#: on — so it does as little as possible on the frames in between.
#:
#: AND IT IS NOT A `QTimer`. v1 gives this one, which is the third of five it
#: has across three files, none of which knows about the others. Here it is a
#: counter on the 16 ms tick, exactly as `reload.py` is and for the same stated
#: reason: independent timers have no defined order within a frame, and a
#: policy that swallows input has an order worth defining.
PERIOD_S = 1.0

#: The screensaver's pieces, in the order the QML's `Loader` chain resolves
#: them — index 0 first. `--saver-order` names them, so this exists to turn a
#: typo into an error at STARTUP rather than into a piece silently dropped from
#: the cycle an hour later.
#:
#: IT IS A SECOND COPY, AND THE TEST IS WHAT MAKES THAT SAFE. `Screensaver.qml`
#: declares `names` for its own use — `silent()` asks about a piece by NAME
#: — and the `Loader` switches on the INDEX, so the QML is the
#: authority on which index is which piece and cannot delegate that to Python.
#: Restating it here is the same situation as `Modal.inset`, whose numbers two
#: Python modules derive from in prose, and it gets the same answer:
#: `test_the_python_and_qml_piece_lists_are_THE_SAME_LIST` compares the two
#: sides, so drift fails the suite rather than the panel. What must NOT happen
#: is the `--saver -1` fault — a count restated in a second file going stale in
#: exactly the change that makes it matter.
SAVER_PIECES = ("lissajous", "partials", "chladni",
                "aurora", "arpeggio", "horizon", "reactor",
                "constellation")

#: `--saver-order random` — the reserved word that asks for the DEFAULT
#: cycling, a random draw over all the pieces avoiding the last 3 shown. It
#: resolves to the EMPTY order, which is what "no flag at all" also hands the
#: QML, so the two are one state by construction rather than two that could
#: drift. It is not the name of any piece, and the assertion below is what
#: drift. It is not the name of any piece, and
#: `test_random_is_reserved_and_can_never_name_a_piece` is what keeps that
#: true if a piece is ever added — a piece named `random` would otherwise be
#: silently unreachable from the flag.
SAVER_RANDOM = "random"


def resolve_saver_order(spec: str, pieces=SAVER_PIECES) -> list[int]:
    """`--saver-order` as written, into indices into `pieces`.

    THREE CASES, and this resolves two of them (the third never gets here):

      * no flag at all       — the default: a RANDOM draw over every piece,
                               avoiding the last 3 shown. Never resolved;
                               `main` passes no order and the QML randomises
                               over its own full list.
      * ``random``           — the same state, asked for by name. Resolves to
                               the EMPTY order — exactly what "no flag" hands
                               the QML — so the two cannot drift apart.
      * an explicit list     — SUPERSEDES the randomisation, by the owner's
                               2026-08-03 decision: these pieces, in this
                               order, literally. A flag whose help says
                               "in this order" and then shuffled would be a
                               lie.

    The list form accepts NAMES (`chladni,aurora`) and INDICES (`2,3`),
    mixed, because the two are useful in different places: a name is what a
    person writing a command line means, and an index is what `render_ui.py
    --saver N` already speaks, so a piece identified while looking at a PNG
    can be pasted here.

    DUPLICATES ARE ALLOWED AND ARE NOT A MISTAKE. `chladni,lissajous,chladni`
    is how you ask for a piece twice as often, and there is no other weighting
    mechanism. A single-piece order is allowed too and simply never advances,
    which is a legitimate way to sit and look at one.

    ``random`` MIXED WITH PIECES IS REFUSED rather than guessed at:
    `random,chladni` asks for two cycling schemes at once, and there is no
    reading of it that honours both.

    Raises `ValueError` naming what was not understood AND what was available —
    an error that says only "bad piece" makes the reader go and find the list,
    and the list is six words long.
    """
    tokens = [t.strip() for t in spec.split(",")]
    tokens = [t for t in tokens if t]
    if not tokens:
        raise ValueError(
            f"--saver-order is empty. Say '{SAVER_RANDOM}', or name at "
            f"least one of: {', '.join(pieces)}")
    if SAVER_RANDOM in tokens:
        if len(tokens) > 1:
            raise ValueError(
                f"--saver-order: '{SAVER_RANDOM}' is the whole request — it "
                f"randomises over every piece, so listing pieces beside it "
                f"asks for two cycling schemes at once")
        return []
    order: list[int] = []
    for token in tokens:
        if token.lstrip("-").isdigit():
            i = int(token)
            if not 0 <= i < len(pieces):
                raise ValueError(
                    f"--saver-order: piece {i} does not exist; there are "
                    f"{len(pieces)} (0..{len(pieces) - 1} = "
                    f"{', '.join(pieces)})")
            order.append(i)
        elif token in pieces:
            order.append(pieces.index(token))
        else:
            raise ValueError(
                f"--saver-order: {token!r} is not a screensaver piece. "
                f"Choose from: {', '.join(pieces)} — or '{SAVER_RANDOM}'")
    return order


class IdlePolicy(QObject):
    """Drives an `IdleMachine` from real input, and swallows the waking tap.

    It publishes to `Device.set_idle_state`, which is the only thing it knows
    about the surface — no window, no QML, no engine. `wiring.py` is not
    involved: this is not an event the core produces, it is a fact about the
    HOST that the core has no way to observe.
    """

    #: A HAND-STARTED saver was just woken BY A TOUCH — the one wake that
    #: means "I came back for the picker". Never emitted for a playing wake
    #: (a menu opening over the surface because somebody played a chord is a
    #: fault), never for a saver the timeout started, and never under
    #: `--no-saver`, whose `sleep_now` refuses before anything is staged.
    #: `app.py` connects it to `ViewState.infoOpen`/`infoView` — the same
    #: route `activitySlot` takes — so `InfoView`'s DEVICE tab, with its
    #: SCREENSAVER row, comes back.
    handSaverWokenByTouch = Signal()

    def __init__(self, app, device, activity_source=None,
                 machine: IdleMachine | None = None, period_s: float = PERIOD_S,
                 parent=None, start_idle: bool = False,
                 screen_up=lambda: False):
        super().__init__(parent)
        #: Is the saver a screen that was swiped to? Asked, never copied:
        #: `ViewState` is where the answer lives.
        self._screen_up = screen_up
        self._device = device
        self._machine = machine or IdleMachine()
        self._activity_source = activity_source
        self._period_s = period_s
        self._pumped_at: float | None = None
        self._last_count = self._read_source()
        # True from the moment a gesture wakes the panel until that gesture
        # ends. Without it the press is swallowed and the RELEASE is not, so a
        # control that never saw the press gets the click.
        self._swallowing = False
        # The device menu's staged intent: this saver was asked for BY HAND,
        # so a touch that wakes it should put the picker back. Set only by
        # `sleep_now`, spent by ANY departure from `saver` (`_publish`), so a
        # playing wake consumes it silently and a LATER, naturally-idle saver
        # can never inherit it.
        self._hand_started = False

        # `--saver-now` DOES NOT FORCE THE STATE, it declines to claim startup
        # as activity. The machine then computes `saver` from an elapsed time
        # that is already past the saver threshold, which means the panel is
        # genuinely idle rather than pinned: the first touch wakes it, the dim
        # threshold still exists behind it, and `state` is still something the
        # policy DERIVED rather than something it was told. Forcing
        # `Device.set_idle_state` would have produced a saver nothing could
        # wake, and the bug would have read as a touch fault.
        #
        # `sleep(now)`, NOT `pump(now)`. Until 2026-09-28 this pumped the
        # machine against a last activity of 0.0, so the elapsed time was the
        # MONOTONIC CLOCK — the machine's uptime — and `--saver-now` on a
        # panel booted less than ten minutes ago came up `dim`, or `awake`,
        # and not in the saver at all. The dev Mac's uptime is days, which is
        # why the test for this passed there and failed on a CI runner that
        # had been up for four minutes. `sleep` sets the elapsed time to the
        # saver threshold by construction, and is what the device menu's
        # SLEEP NOW already uses for the same reason; the pump that follows
        # is what DERIVES the state from it.
        if start_idle:
            self._machine.sleep(time.monotonic())
            self._machine.pump(time.monotonic())
        else:
            self._machine.activity(time.monotonic())
        self._publish()

        self._app = app
        app.installEventFilter(self)

    def close(self) -> None:
        """Stop filtering. Idempotent.

        AN APPLICATION-WIDE EVENT FILTER IS A GLOBAL COST THAT OUTLIVES ITS
        OWNER'S LOGICAL LIFETIME. Qt removes it when the object is destroyed,
        which for a parented QObject means "whenever the parent is collected"
        — and under a test suite that is late, or never. Measured: filters are
        consulted in order for EVERY event, at about 0.9 microseconds each, so
        200 leaked ones turn 2,000 events from 45 ms into 166 ms. The v2 suite
        builds several hundred surfaces and went from 47 s to 157 s the moment
        this class existed, with every test passing — a slowdown, not a
        failure, which is the kind of regression nobody bisects.

        So the lifetime is explicit. `main()` closes it on `aboutToQuit` and
        both test harnesses close it on teardown.
        """
        if self._app is not None:
            self._app.removeEventFilter(self)
            self._app = None

    # ── State ────────────────────────────────────────────────────────────

    @property
    def state(self) -> str:
        return self._machine.state

    def wake(self) -> None:
        """Treat now as activity.

        Public so a test, or anything else that counts as use, can say so
        without synthesising an event — `--no-saver` holds the panel awake
        through this rather than by not building the policy at all, so the
        state is still computed and still reported and only the OUTCOME is
        pinned. A policy that was not there could not be asked what it thought.
        """
        self._machine.activity(time.monotonic())
        self._publish()

    def sleep_now(self) -> None:
        """Enter the screensaver NOW, by the same road the timeout takes.

        The device menu's manual trigger. It copies `--saver-now`'s design
        (see `__init__`): nothing here forces `Device.idleState` — the
        machine's clock is backdated and the state is then DERIVED through
        `pump`, so the panel is genuinely idle rather than pinned. A touch
        wakes it through the ordinary rule, the dim threshold sits behind it
        again the moment it wakes, and `NeverIdle` refuses this for free,
        because its `pump` publishes `awake` whatever the machine holds.

        THE TRIGGERING GESTURE CANNOT CANCEL THE TRIGGER, and that is by
        sequence rather than by suppression: a `TapHandler` fires on the
        RELEASE, so the whole gesture has already passed through the event
        filter — and been counted as activity — by the time this runs. The
        backdate lands after the gesture's last event, so the FIRST input to
        arrive while asleep is a fresh gesture, which the filter swallows
        and which only wakes. Nothing here consumes anything.

        `_last_count` is synced first: notes played since the last poll are
        history, not a veto — without this, `pump` would read the stale
        counter as fresh activity and silently cancel the request. Playing
        AFTER the trigger still wakes the panel, exactly as it should.

        AND THE INTENT IS STAGED, before the pump that derives the state:
        this saver was asked for by hand, so the wake that ends it decides
        whether the picker comes back (see `handSaverWokenByTouch`). Staged
        HERE and nowhere else, which is what keeps a timed-out saver and a
        `--saver-now` start from ever returning to a menu nobody opened.
        """
        self._last_count = self._read_source()
        self._hand_started = True
        self._machine.sleep(time.monotonic())
        log.info("screensaver asked for by hand — idleness backdated")
        self.pump()

    def _read_source(self) -> int:
        if self._activity_source is None:
            return 0
        try:
            return int(self._activity_source())
        except Exception:  # noqa: BLE001 — see below
            # A source that raises must not stop the panel dimming; the whole
            # point of polling a counter is that this file cannot be broken by
            # what produces it.
            return 0

    def _publish(self) -> None:
        """Tell the surface, and SAY SO IN THE LOG.

        The log line is not decoration. `/dev/fb0` is not the panel — X runs
        the modesetting driver and scans out its own DRM buffers, so the legacy
        framebuffer is a stale view left over from the console and reads as a
        plausible mostly-black screenshot rather than as an error. **There is
        no way to screenshot the running panel over ssh**, so a state that
        changes what the whole surface looks like has to be confirmable from
        the log or it cannot be confirmed remotely at all.

        Once per TRANSITION, never per tick: this runs every second for as long
        as the instrument is switched on, and a line a second would bury the
        eight that answer anything.
        """
        was = self._device.idleState
        self._device.set_idle_state(self._machine.state)
        if self._machine.state != was:
            # ANY departure from the saver spends the hand-trigger intent —
            # this is the consume half of `handSaverWokenByTouch`'s design.
            # A playing wake ends here, silently; the event filter captured
            # its verdict BEFORE waking, so the touch wake still emits.
            if was == SAVER:
                self._hand_started = False
            log.info("panel %s", self._SAID[self._machine.state])
        self._device.set_saver_live(self._live())

    def _live(self) -> bool:
        """The saver is up because somebody ASKED for it."""
        return self._hand_started and self._machine.state == SAVER

    #: What each state is called in the log. Spelt out rather than printing the
    #: id, because "saver" alone does not say whether it just started or just
    #: ended and the transition is the whole content of the line.
    _SAID = {"awake": "awake", "dim": "dimmed (3 min idle)",
             "saver": "screensaving"}

    def poll(self, now: float) -> None:
        """Called every 16 ms frame; does its work at most once a second.

        One float comparison on the frames it does nothing, which is 62 of
        every 63. Same shape as `reload.py`, and it is `Timers` that decides
        WHEN within the frame — after the engine, so the state published is
        computed against the same instant everything else this frame used.
        """
        if self._pumped_at is not None and now - self._pumped_at < self._period_s:
            return
        self._pumped_at = now
        self.pump()

    def pump(self) -> None:
        """Recompute and publish. Public so a test can advance it directly."""
        count = self._read_source()
        if count != self._last_count and self._live():
            # A HAND-STARTED saver is a performance visual: notes under it
            # are what it draws, not a wake (patch-savers design §5.2). The
            # counter is still synced, so the first poll after a touch does
            # not read a phrase's worth of notes as fresh activity.
            self._last_count = count
            self._machine.pump(time.monotonic(),
                               device_present=bool(self._device.seen))
        elif count != self._last_count:
            self._last_count = count
            self._machine.activity(time.monotonic())
        else:
            self._machine.pump(time.monotonic(),
                               device_present=bool(self._device.seen))
        self._publish()

    # ── Input ────────────────────────────────────────────────────────────

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if kind not in WAKING:
            return False

        on_screen = self._machine.state == SAVER and self._screen_up()
        if on_screen and kind != QEvent.KeyPress:
            return False                    # the visualizer's own gesture

        was_asleep = self._machine.state != AWAKE
        # The picker-return verdict, read BEFORE the wake spends the intent:
        # `wake()` publishes `awake`, and `_publish` clears `_hand_started`
        # on any departure from `saver`. Decided on the machine's state, not
        # the model's, for the same reason `was_asleep` is.
        reopen = (self._hand_started and self._machine.state == SAVER
                  and not on_screen)
        self.wake()
        if reopen:
            # After the wake, so the menu opens over an awake panel — and
            # opening it is itself activity, which is fine and cannot loop:
            # nothing here calls `sleep_now`, only a finger on a piece does.
            log.info("hand-started saver woken by touch — "
                     "returning to the picker")
            self.handSaverWokenByTouch.emit()

        if was_asleep and kind in GESTURE_START:
            self._swallowing = True
        if self._swallowing:
            if kind in GESTURE_END:
                self._swallowing = False
            return True                     # consumed: it only woke the panel

        # A bare move or wheel arriving while asleep wakes without being
        # swallowed — there is no gesture to swallow, and consuming a MouseMove
        # would strand whatever was tracking it.
        return False


class NeverIdle(IdlePolicy):
    """`--no-saver`: the panel stays awake, and still says so.

    A SUBCLASS RATHER THAN A MISSING OBJECT. Not building the policy would mean
    `Device.idleState` was whatever it was initialised to, with nothing
    maintaining it and nothing able to answer "what does the panel think it is
    doing" — and the flag would then be untestable except by its absence. Here
    the machine still runs, the input is still watched, and the one thing that
    changes is that the state published is always `awake`.

    It follows that the waking tap is never swallowed under this flag, which is
    correct: nothing was ever asleep to wake.
    """

    def __init__(self, *args, start_idle: bool = False, **kwargs):
        """`start_idle` IS REFUSED HERE, and it used to be published.

        MEASURED: `NeverIdle(app, device, start_idle=True)` put `saver` on the
        model and `panel screensaving` in the log, from the base class's
        constructor — because `pump` was the only thing overridden and the
        opening state is not pumped, it is computed once in `__init__` before
        this class has any say. The docstring above said "the one thing that
        changes is that the state published is always `awake`", and that was
        false for exactly one instant: the first one.

        Nothing reaches it today, and that is the whole reason it survived.
        `main()` refuses `--no-saver` alongside `--saver-now` outright, and
        `build_shell` passes `saver_now and not no_saver` besides — two guards
        in the caller for an invariant that belongs to the class. A guard that
        lives in the caller is a guard the next caller does not have.
        """
        super().__init__(*args, start_idle=False, **kwargs)

    def pump(self) -> None:
        self._machine.activity(time.monotonic())
        self._publish()

    def sleep_now(self) -> None:
        """Refused, and SAID — the flag's whole meaning is "never screensave".

        The surface disables the device menu's saver row off
        `Device.saverAllowed`, so nothing reaches this in ordinary use; the
        override exists so that a caller that does cannot log "idleness
        backdated" about a machine whose published state is pinned awake.
        """
        log.info("screensaver by hand refused: --no-saver")
        self.pump()
