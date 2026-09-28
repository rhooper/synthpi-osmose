################################################################################
# remote.py — who has the instrument, as a badge and a listing. Registered as
# `Remote` under `Osmose`.
#
# The owner asked for the screen to show remote-control status when yielding or
# offline. This is the model behind that; `Header.qml` draws the badge and the
# patch detail's INFO view draws the listing.
#
# ─── IT PERSISTS, AND THAT IS THE ONE DIFFERENCE FROM THE FAULT FLASH ────────
#
# `Log.flashText` arms for `FLASH_S` = 4 s because a fault is an EVENT: it
# happened, you were told, and the lane goes back to READING duty. This reports
# a STATE, and a state indicator that times out is a lie the moment it does —
# the remote client is still holding the instrument at second five.
#
# It still rides the TICK rather than a QML `Timer`, because there is nothing
# to time: the badge changes when the server tells it to and at no other
# moment. `test_a_frozen_surface_has_NOTHING_still_moving_in_it` has nothing to
# catch here for the same reason it has nothing to catch on the fault flash.
#
# ─── IT IS DRAWN FOR `yield` AND `offline` AND NEVER FOR `share` ─────────────
#
# `share` changes nothing about the instrument — it is the no-op, and it is the
# default precisely so that a client which says nothing about the instrument
# does nothing to it. Marking it would train the eye to ignore the badge, which
# is the failure mode of every indicator that is usually on.
#
# ─── THE LISTING IS THE OTHER HALF ──────────────────────────────────────────
#
# The badge says THAT somebody has it; the INFO view says WHO, in what mode,
# since when — and where the socket is, which is the only place a person at the
# panel can learn it. Tapping the badge opens exactly that view.
################################################################################


from PySide6.QtCore import Property, QObject, Signal

from ...control.protocol import DEFAULT_MODE, EXCLUSIVE

#: What the badge says, per mode. `share` is absent on purpose — see the
#: header — and `.get(mode, "")` is what makes absence mean "draw nothing"
#: rather than needing a fourth entry that says so.
BADGES = {"yield": "REMOTE", "offline": "REMOTE · OFFLINE"}


class Remote(QObject):
    """The control socket's state, as the panel shows it.

    Written ONLY by `qt/control.py`, through `set_state`. Like every model
    here it can be tested by setting a property and reading a signal, with no
    socket, no engine and no instrument behind it.
    """

    stateChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._mode = DEFAULT_MODE
        self._clients: list[dict] = []
        self._socket = ""
        self._tcp = ""

    # ── What the server writes ───────────────────────────────────────────

    def set_state(self, *, mode: str = DEFAULT_MODE, clients=(),
                  socket: str = "", tcp: str = "") -> None:
        """The whole state, every time, in one emission.

        ONE SETTER RATHER THAN FOUR, for the reason `ViewState.dismissModals`
        is one method: four assignments are four notifications and four
        chances for the surface to draw a badge for a mode whose holder has
        already gone.
        """
        clients = [dict(entry) for entry in clients]
        if (mode, clients, socket, tcp) == (self._mode, self._clients,
                                            self._socket, self._tcp):
            return
        self._mode = mode if mode in EXCLUSIVE else DEFAULT_MODE
        self._clients = clients
        self._socket = socket
        self._tcp = tcp
        self.stateChanged.emit()

    # ── What QML binds to ────────────────────────────────────────────────

    @Property(str, notify=stateChanged)
    def badge(self) -> str:
        """`REMOTE`, `REMOTE · OFFLINE`, or "" — which means draw nothing.

        A STRING AND NOT A BOOLEAN PAIR, so the header has one thing to test
        and one thing to draw. `Log.flashText` is the same shape for the same
        reason, and the two share the lane.
        """
        return BADGES.get(self._mode, "")

    @Property(str, notify=stateChanged)
    def mode(self) -> str:
        return self._mode

    @Property(int, notify=stateChanged)
    def count(self) -> int:
        """How many clients are attached, INCLUDING the ones on `share`.

        The badge deliberately ignores `share`; this does not, because the
        INFO view's question is "who is talking to this panel" and a client
        that is only watching the log is still an answer to it.
        """
        return len(self._clients)

    @Property(list, notify=stateChanged)
    def clients(self) -> list:
        """Each client as `{client, peer, instrument, since}` for the listing.

        `since` ARRIVES ALREADY FORMATTED, as `14:02:11`. It used to be a wall
        clock float turned into a time here, and that was the third of three
        places doing the same `strftime` — the reason `status` once printed
        `"since": 1785952529.657851` about the very connection the mode
        refusal described as `since 14:02:11`. `protocol.Session.stamp()` is
        the only one now, which also keeps a QML `Date` round-trip out of it
        on a machine whose clock is set by hand.
        """
        return list(self._clients)

    @Property(str, notify=stateChanged)
    def endpoint(self) -> str:
        """Where the socket is, verbatim. THE PANEL IS THE ONLY PLACE SOMEBODY
        STANDING AT THE INSTRUMENT CAN LEARN THIS — the startup banner is in
        an `.xsession-errors` that needs ssh, and the path depends on four
        fallback rules and possibly on a `--socket` flag nothing else can
        derive."""
        if self._socket and self._tcp:
            return "%s  ·  tcp %s" % (self._socket, self._tcp)
        return self._socket or (("tcp %s" % self._tcp) if self._tcp else "")

    @Property(str, notify=stateChanged)
    def summary(self) -> str:
        """The whole listing as one line for the INFO view's value column.

        THREE STATES, THREE WORDINGS, which is the same argument
        `Wire.notice` makes: "no socket", "nobody attached" and "two clients"
        are different facts and an empty string for the first two would make
        a listening socket with nobody on it look like a broken one.
        """
        if not self._socket and not self._tcp:
            return "no control socket"
        if not self._clients:
            return "listening — nobody attached"
        return "  ·  ".join(
            "%s (%s, %s%s)" % (entry.get("client") or "anonymous",
                               entry.get("peer", "?"),
                               entry.get("instrument", DEFAULT_MODE),
                               _since(entry.get("since")))
            for entry in self._clients)


def _since(when) -> str:
    """` since 14:02:11`, or nothing at all when the server said nothing.

    THE SERVER FORMATS IT, AND THIS ONLY WRAPS IT. There were three spellings
    of one idea — `Session.stamp()`, the mode refusal's own `strftime`, and a
    `float(when)` here — and the panel and `status` disagreed about the same
    connection because of it. `protocol.Session.stamp()` is the one that
    survives, so a change of format reaches every reader at once.

    Time of day only, like every other line this project prints: the date is
    in the startup banner and lightdm truncates the log per session, so one
    file is one session and a date on every row would be noise.
    """
    text = str(when or "").strip()
    return f" since {text}" if text else ""
