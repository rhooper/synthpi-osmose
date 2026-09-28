################################################################################
# test_wire_view.py — the MIDI ring, live, on the INFO view's right-hand pane.
#
# TWO HALVES, AND BOTH ARE NEEDED. The model half drives `Wire` against a real
# seeded ring with no Qt scene at all — that is where the filters, the pause,
# the rate and the four empty-state wordings are pinned. The surface half puts
# the pane ON SCREEN, because this project's standing lesson is that a model
# test can never say the model reaches pixels: every control honoured
# `staleValues` for weeks while nothing bound the top of the chain.
#
# THE FOURTH WORDING, ADDED 2026-08-06: `--proxy`/`--proxy-socket` never feed
# the local ring on purpose (`build_router`'s own docstring), so a proxied
# session's ring is real but PERMANENTLY EMPTY — and before this it read
# through `notice` exactly like a healthy, quiet local instrument. The two
# are now different facts and different sentences; see `Wire.proxied`.
#
# THE FIXTURE IS THE FIRST THING TO CHECK IF THESE GO QUIET. `tests/surface.py`
# seeds the shell's ring through `build_ring` — an unseeded one renders `the
# midi ring is off`, and every assertion below would then hold against a pane
# that is not there. `test_the_seed_reaches_the_pane` is the non-vacuity floor.
################################################################################

import pytest
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest

from osmose.qt import probe
from osmose.qt.models.wire import (
    CHANNELS,
    DIRECTIONS,
    KINDS,
    MAX_ROWS,
    Wire,
    port_tag,
)

from .surface import (
    RING_MB,
    Surface,
    appearance,
    descend,
    run_for,
    seeded_ring,
)


@pytest.fixture
def ring():
    return seeded_ring(RING_MB)


@pytest.fixture
def wire(ring):
    """A `Wire` already watching a seeded ring. No Qt scene anywhere."""
    model = Wire()
    model.attach(ring)
    model.watching = True
    return model


@pytest.fixture
def surface(param_map, tmp_path):
    built = Surface(param_map, tmp_path)
    built.models.view.infoOpen = True
    built.models.view.infoView = "diagnostics"
    run_for(0.08)
    yield built
    built.close()


def on_wire(surface):
    surface.models.view.detailPane = "wire"
    run_for(0.08)


def lines(model) -> list[str]:
    return [model.data(model.index(row, 0), Wire.Line)
            for row in range(model.rowCount())]


# ── The filters ───────────────────────────────────────────────────────────────

def test_a_system_message_survives_EVERY_kind_filter():
    """0xF0 is in every restricted set, and that is the load-bearing one.

    The USB ports stopped ignoring sysex, timing and active sensing on
    2026-08-03 for exactly one reason: so that the first system message this
    instrument ever sends lands in the ring. A kind filter able to hide it
    would undo the change that made this pane worth having — and it would do it
    silently, since the honest negative from a quiet wire is *nothing arrived*
    and the dishonest one looks identical.
    """
    restricted = [(label, kinds) for label, kinds in KINDS if kinds is not None]
    assert restricted, "every kind is unrestricted — the filter does nothing"
    missing = [label for label, kinds in restricted if 0xF0 not in kinds]
    assert not missing, (
        f"{missing} would hide a sysex, a clock or an active sense — the three "
        f"things nobody here has ever seen and the whole reason the ports stopped "
        f"ignoring anything")


def test_NO_BULK_drops_the_configuration_carrier_and_keeps_everything_else(wire, ring):
    """The chip that makes the pane readable, measured against a real dump.

    ch16 poly key pressure is the Haken bulk carrier — 290 of a 943-message
    configuration dump — and in all 45,029 committed messages every single 0xA0
    is on channel 16. So on this instrument this chip drops the configuration
    bulk and nothing else, and the seed is checked for that premise rather than
    the premise being restated.
    """
    bulk = [event for event in ring.tail(MAX_ROWS)
            if event.data and event.data[0] & 0xF0 == 0xA0]
    assert bulk, "the seed carries no ch16 sData — NO BULK filters nothing"
    assert all(event.data[0] & 0x0F == 15 for event in bulk), (
        "the seed has poly key pressure off channel 16, which this filter's "
        "whole justification says does not happen on this instrument")

    while wire.kindLabel != "ALL":
        wire.cycleKind()
    assert any("sData" in line for line in lines(wire)), \
        "ALL is not showing the bulk, so NO BULK cannot be shown to drop it"
    while wire.kindLabel != "NO BULK":
        wire.cycleKind()
    assert wire.rowCount() > 0
    assert not any("sData" in line for line in lines(wire))

    # ...AND THE DROP HAPPENS AT THE RING, not after it. The whole rate
    # argument rests on `_walk` rejecting on the first payload byte without
    # building an `Event`, so a model that filtered its own output would cost
    # exactly what the filter exists to save.
    admitted = dict(KINDS)["NO BULK"]
    assert 0xA0 not in admitted and 0x90 in admitted


def test_every_filter_cycles_back_to_where_it_started(wire):
    """A chip is the ONLY way to reach these states, so it must reach them all.

    A cycle that could not get home would strand the pane in a filtered state
    with no way out but reopening the modal.
    """
    for label, cycle, states in (
            ("direction", wire.cycleDirection, DIRECTIONS),
            ("channel", wire.cycleChannel, CHANNELS),
            ("kind", wire.cycleKind, KINDS)):
        seen = []
        for _ in range(len(states)):
            seen.append({"direction": wire.directionLabel,
                         "channel": wire.channelLabel,
                         "kind": wire.kindLabel}[label])
            cycle()
        assert sorted(seen) == sorted(name for name, _ in states), (
            f"the {label} chip does not visit every state: {seen}")


def test_the_port_chip_offers_only_ports_the_RING_has_seen(wire, ring):
    """Off `Ring.ports`, never a list in the QML.

    A chip offering a port no transport opened would filter every row away, and
    an empty list with a port name over it is indistinguishable from a quiet
    cable. `--no-midi` opens none at all.
    """
    assert ring.ports, "the seeded ring registered no ports"
    seen = [wire.portLabel]
    for _ in range(len(ring.ports)):
        wire.cyclePort()
        seen.append(wire.portLabel)
    assert seen[0] == "ALL PORTS"
    assert seen[1:] == [port_tag(name) for name in ring.ports]
    wire.cyclePort()
    assert wire.portLabel == "ALL PORTS", "the port chip cannot get home"

    empty = Wire()
    empty.attach(None)
    empty.cyclePort()
    assert empty.portLabel == "ALL PORTS"


def test_the_direction_filter_reaches_what_WE_sent(wire, ring):
    """The half that explains the one documented crash mode.

    `NEVER TRANSMIT WHILE A PRESET CHANGE IS UNDERWAY` is about outbound
    traffic, so a viewer that could not isolate it would be missing the half
    the ring was built for.
    """
    while wire.kindLabel != "ALL":
        wire.cycleKind()
    while wire.directionLabel != "OUT":
        wire.cycleDirection()
    ours = lines(wire)
    assert ours, "the seed carries nothing outbound"
    assert all(" -> " in line for line in ours)
    assert len(ours) < wire_count_unfiltered(ring), \
        "OUT is showing everything, so it is filtering nothing"


def wire_count_unfiltered(ring) -> int:
    return len(ring.tail(MAX_ROWS))


# ── Pause, watching, and what the ring keeps doing regardless ─────────────────

def test_PAUSE_stops_the_MODEL_and_never_the_RING(wire, ring):
    """The forensic record wins over the view, which is the standing rule.

    A pause that punched a hole in the buffer would be the convenience
    compromising the thing it is a convenience for — and the hole would be
    invisible afterwards, because a ring dump says nothing about what it was
    never handed.
    """
    wire.paused = True
    before_rows, before_messages = wire.rowCount(), ring.messages
    port = ring.port("Osmose Haken")
    for _ in range(20):
        port.inbound(b"\xbf\x6d\x15")
    wire.poll(1.0)
    assert wire.rowCount() == before_rows, "a paused view is still appending"
    assert ring.messages == before_messages + 20, \
        "the ring stopped recording while the view was paused"

    wire.paused = False
    assert wire.rowCount() > 0
    assert lines(wire)[0].endswith("ch16 cc 109 = 21"), \
        "unpausing did not jump to the newest"


def test_nothing_is_decoded_while_nobody_is_looking(ring):
    """`watching` is set from the pane's own visibility, and it must gate hard.

    The pane lives inside a modal that is shut almost always, and at 450
    messages a second an ungated model would format four hundred strings a
    second for nobody, for ever.
    """
    model = Wire()
    model.attach(ring)
    assert model.rowCount() == 0

    port = ring.port("Osmose Haken")
    port.inbound(b"\xbf\x6d\x15")
    model.poll(1.0)
    assert model.rowCount() == 0, "a hidden pane decoded a message"

    model.watching = True
    assert model.rowCount() > 0
    model.watching = False
    assert model.rowCount() == 0, \
        "the rows outlive the pane — a formatted copy of a ring nobody can see"


def test_the_newest_message_is_the_FIRST_row(wire, ring):
    """Newest first, like the log pane above it.

    Both answers to *what just happened* read the same way round, and a live
    list resting at its top never has to scroll to show the newest thing.
    """
    ring.port("Osmose Haken").outbound(b"\xbf\x00\x1f")
    wire.poll(1.0)
    assert lines(wire)[0].endswith("ch16 cc 0 = 31")
    assert " -> " in lines(wire)[0]


def test_what_went_past_unread_is_COUNTED(wire, ring):
    """A gap the view never saw has to say so, or it is a lie of omission.

    `since()` bounds its own work at `SCAN` records, so a frame that did not
    happen — a rebuild, a stall — silently moves the floor past the cursor. The
    status line carries the number.
    """
    assert "SKIPPED" not in wire.status
    port = ring.port("Osmose Haken")
    for _ in range(6000):                       # comfortably past SCAN
        port.inbound(b"\xbf\x6d\x15")
    wire.poll(1.0)
    assert "SKIPPED" in wire.status, (
        f"6,000 messages went past a bounded walk and the pane says "
        f"{wire.status!r}")


def test_an_empty_pane_says_WHICH_kind_of_empty(ring):
    """Four states, four wordings, and they are four different facts.

    A recorder that is switched off, a wire with nothing on it, a filter that
    matches nothing, and a session that is PROXIED — so its own ring is real
    but never fed — all render as no rows. Reporting any one of these as
    another would be this project's strongest negative drawn from the wrong
    evidence, and the proxied case is the sharpest: it is the one state that
    used to be indistinguishable from a healthy, quiet instrument.
    """
    off = Wire()
    off.attach(None)
    off.watching = True
    assert "ring is off" in off.notice

    from osmose.wire.ring import Ring
    quiet = Wire()
    quiet.attach(Ring(megabytes=RING_MB))
    quiet.watching = True
    assert "crossed the wire yet" in quiet.notice

    # THE RING IS REAL, exactly like `quiet`'s above — `attach(ring,
    # proxied=True)` is the ONLY difference — and that is the point: the two
    # cases are otherwise identical (a live `Ring` object with zero
    # messages), and only the flag `build_shell` computes off its own
    # `--proxy`/`--proxy-socket` arguments tells them apart.
    proxied = Wire()
    proxied.attach(Ring(megabytes=RING_MB), proxied=True)
    proxied.watching = True
    assert proxied.proxied is True
    assert not quiet.proxied and not off.proxied
    assert "proxied" in proxied.notice
    assert "osmosectl" in proxied.notice

    # The PLAY port on channel 16: that port carries the keybed's own MPE, and
    # a member channel is never 16 here — a real combination that really finds
    # nothing, rather than a filter invented to be empty.
    narrow = Wire()
    narrow.attach(ring)
    narrow.watching = True
    while narrow.portLabel != "PLAY":
        narrow.cyclePort()
    while narrow.channelLabel != "CH 16":
        narrow.cycleChannel()
    assert narrow.rowCount() == 0
    assert "matches this filter" in narrow.notice

    notices = (off.notice, quiet.notice, proxied.notice, narrow.notice)
    assert len(set(notices)) == len(notices), \
        f"four states must read as four facts, not: {notices}"


def test_the_status_states_BOTH_rates(wire, ring):
    """A filtered view says nothing about how loud the wire is.

    Four rows a second over an instrument doing four hundred would read as a
    quiet instrument, which is the wrong conclusion to hand somebody looking
    for a fault.
    """
    wire.poll(0.0)
    port = ring.port("Osmose Haken")
    for _ in range(100):
        port.inbound(b"\xaf\x01\x02")           # ch16 sData: dropped by NO BULK
    for _ in range(10):
        port.inbound(b"\xbf\x6d\x15")
    wire.poll(2.0)
    assert "/s wire" in wire.status and "/s shown" in wire.status
    wire_rate = int(wire.status.split("/s wire")[0].split()[-1])
    shown_rate = int(wire.status.split("/s shown")[0].split()[-1])
    assert wire_rate > shown_rate > 0, (
        f"the two rates do not tell the filter's story: {wire.status!r}")


def test_a_row_carries_the_stamp_the_LOG_prints(wire):
    """`12:04:31.882`, hours included, because the log pane says the same.

    Lining the two up by eye is what the ring's per-chunk wall clock exists
    for, and the offline reader's `--at 15:42:37.358` takes the same string.
    """
    first = lines(wire)[0]
    stamp, arrow, tag = first.split()[0], first.split()[1], first.split()[2]
    assert len(stamp) == len("12:04:31.882") and stamp.count(":") == 2
    assert arrow in ("->", "<-")
    assert tag in ("HAKEN", "PLAY")


def test_the_port_tag_is_a_truncation_and_not_an_invention():
    assert port_tag("Osmose Haken") == "HAKEN"
    assert port_tag("Osmose Play") == "PLAY"
    assert port_tag("") == ""


# ── ...and on screen ─────────────────────────────────────────────────────────

def test_the_seed_reaches_the_pane(surface):
    """NON-VACUITY, and the first thing to check when this file goes quiet.

    An empty wire pane is a dead browser in this feature's own dimension: the
    notice, the row colours, the scroll hint and every geometry check below
    would hold against a list that is not there.
    """
    on_wire(surface)
    assert surface.models.wire.available, \
        "the fixture built no ring — see tests/surface.py's build_ring swap"
    assert surface.models.wire.count > 20
    assert surface.find("detailWireList").isVisible()
    assert surface.models.wire.notice == ""
    surface.assert_quiet()


def test_a_proxied_shell_threads_the_flag_from_build_shell_to_the_MODEL(
        param_map, tmp_path):
    """The fix, proven at the exact seam it was made in.

    `Surface(proxy_tcp=..., wire_seeded=False)` builds a REAL shell the same
    way `python3 -m osmose.qt.app --proxy HOST:PORT` does: `build_router` is
    FAKED — no socket, real or fake, is ever touched (see `Surface`'s own
    docstring on `proxy_tcp`) — but `build_shell` still computes `proxied`
    off its own arguments and `Wiring` still threads it through to
    `Wire.attach`, exactly as it would with a real `ProxyTransport`.
    `wire_seeded=False` is the other half: a proxied session's ring is REAL
    (`available` stays True) and genuinely never fed, so this is the one
    fixture combination that reproduces "empty because proxied" rather than
    "empty because the fixture forgot to seed it".
    """
    surface = Surface(param_map, tmp_path,
                      proxy_tcp=("fake-remote.example", 5510),
                      wire_seeded=False)
    try:
        assert surface.models.wire.available, (
            "a proxied session still builds a real local ring — see "
            "build_router's own docstring, THE PROXY PATH DOES NOT FEED ring")
        assert surface.models.wire.proxied is True
        assert surface.models.wire.count == 0
        surface.assert_quiet()
    finally:
        surface.close()


def test_a_proxied_session_shows_an_HONEST_wire_pane(param_map, tmp_path):
    """The bug this file exists to close, seen the way a person would.

    Before this fix, a proxied session's WIRE pane read exactly like
    `test_the_seed_reaches_the_pane`'s healthy instrument would if its seed
    were removed — `nothing has crossed the wire yet` — for the opposite
    reason: not a quiet cable, but NO ROUTE TO ANY DATA AT ALL. The three
    facts below (proxied, off, quiet) must each print as their own sentence.
    """
    surface = Surface(param_map, tmp_path,
                      proxy_tcp=("fake-remote.example", 5510),
                      wire_seeded=False)
    try:
        surface.models.view.infoOpen = True
        surface.models.view.infoView = "diagnostics"
        run_for(0.08)
        on_wire(surface)
        assert surface.find("detailWireList").isVisible()
        assert surface.models.wire.count == 0
        notice = surface.models.wire.notice
        assert "proxied" in notice
        assert "ring is off" not in notice
        assert "crossed the wire yet" not in notice
        # THE SAME `Text` NODE the other two empty states already draw
        # through — `Diagnostics.qml`'s notice Text binds `Wire.notice`
        # unconditionally — so the visual language (colour, family, size)
        # is shared by construction and needs no separate assertion here.
        surface.assert_quiet()
    finally:
        surface.close()


def test_the_pane_is_INSIDE_the_screen_that_clips_it(surface):
    """A Row lays out past its parent quite happily and `InfoView` clips.

    A pane drawn past the screen's edge is not a warning and not an overflow
    indicator; it is simply a row that is not on screen.
    """
    on_wire(surface)
    panel = probe.named(surface.window, "infoView")
    edge = panel.mapToScene(QPointF(panel.width(), panel.height()))
    for name in ("detailSidePane", "detailWireList", "wireKind"):
        item = surface.named(name)
        corner = item.mapToScene(QPointF(item.width(), item.height()))
        assert corner.x() <= edge.x() + 1 and corner.y() <= edge.y() + 1, (
            f"{name} reaches ({corner.x():.0f},{corner.y():.0f}), past the "
            f"panel's ({edge.x():.0f},{edge.y():.0f}) — it is clipped away")
    surface.assert_quiet()


def test_the_filter_strip_fits_the_pane(surface):
    """MEASURED, because a font change is what would break it.

    Every width budget on this panel was measured against Piboto Condensed and
    the suite runs on DejaVu Sans, which is wider — so this passing here is the
    stronger direction. Nothing on screen says when a budget stops being met: a
    chip simply leaves the pane.
    """
    on_wire(surface)
    pane = surface.named("detailSidePane")
    chips = [surface.named(name) for name in
             ("wirePause", "wireDirection", "wirePort", "wireChannel",
              "wireKind")]
    spent = sum(chip.width() for chip in chips) + 6 * (len(chips) - 1)
    assert spent <= pane.width(), (
        f"the five filter chips want {spent:.0f}px of the pane's "
        f"{pane.width():.0f} — the last of them is off the surface")
    right = max(chip.mapToItem(pane, QPointF(chip.width(), 0)).x()
                for chip in chips)
    assert right <= pane.width()
    surface.assert_quiet()


def test_the_status_line_FITS_beside_the_segments(surface):
    """It did not, for one render, and nothing on screen said so.

    The line is `ElideLeft` in the ~342px left over beside LOG and WIRE, so a
    field too many pushes the MESSAGE COUNT off the left-hand end and the pane
    reads `… msg · 0/s wire · 0/s shown · PAUSED`. Elision is the backstop and
    not the plan; this asserts the backstop is not earning its keep in the
    ordinary state, which is the same shape as the preset panel's 190px.
    """
    on_wire(surface)
    surface.models.wire.paused = True           # the state it broke in
    run_for(0.05)
    status = surface.named("detailPaneStatus")
    assert status.property("text"), "the status line is empty"
    assert not status.property("truncated"), (
        f"the status line elides at rest: {status.property('text')!r} in "
        f"{status.width():.0f}px")
    surface.assert_quiet()


def test_every_chip_is_big_enough_for_a_finger_and_ANSWERS_one(surface):
    """The pane's own press sweep: `test_press.py` never opens this modal.

    Reachability is not enough — a control that takes a tap and does not change
    appearance is indistinguishable on glass from one whose target is in the
    wrong place, which is a fault this project has actually had.
    """
    on_wire(surface)
    names = ("wirePause", "wireDirection", "wirePort", "wireChannel",
             "wireKind", "detailPaneSegment")
    inert, small = [], []
    for name in names:
        for item in probe.find_all(surface.window, name):
            if min(item.width(), item.height()) < 28:
                small.append(f"{name} {item.width():.0f}x{item.height():.0f}")
            before = appearance(item)
            centre = item.mapToScene(QPointF(item.width() / 2,
                                             item.height() / 2))
            QTest.mousePress(surface.window, Qt.LeftButton, Qt.NoModifier,
                             centre.toPoint())
            run_for(0.03)
            if appearance(item) == before:
                inert.append(name)
            QTest.mouseRelease(surface.window, Qt.LeftButton, Qt.NoModifier,
                               centre.toPoint())
            run_for(0.03)
            on_wire(surface)                    # a tap may have changed the pane
    assert not small, f"under the 28px finger minimum: {small}"
    assert not inert, f"these take a press and do not react: {inert}"
    surface.assert_quiet()


def test_watching_follows_the_panes_own_visibility(surface):
    """The gate that keeps this free when nobody is looking.

    A chain can be correct with its top end unattached — every control honoured
    `staleValues` while nothing bound the top — so this asserts the LIVE tree's
    visibility drives the model, not that the model has the property.
    """
    assert surface.models.wire.watching is False, \
        "the wire model is decoding with the LOG pane up"
    on_wire(surface)
    assert surface.models.wire.watching is True
    surface.models.view.detailPane = "log"
    run_for(0.08)
    assert surface.models.wire.watching is False
    surface.assert_quiet()


def test_a_fault_lands_on_the_LOG_and_never_on_the_WIRE(surface):
    """Tapping the header's FAULT flash opens this view, and it must answer.

    Arriving at MIDI traffic is a poor answer to *something threw* — and the
    trigger is `infoView` being SET rather than changing, since `InfoView`
    may already be on DIAGNOSTICS. `infoOpen`'s own reset (to DIAGNOSTICS)
    cannot cover that path on its own — a screen already open on
    DIAGNOSTICS never re-triggers it — so `infoView`'s OWN setter carries
    the reset unconditionally, exactly what the FAULT flash's own tap needs.
    """
    on_wire(surface)
    assert surface.models.view.detailPane == "wire"
    surface.models.view.infoView = "diagnostics"  # what the flash's tap does
    run_for(0.08)
    assert surface.models.view.detailPane == "log", (
        "a fault opened DIAGNOSTICS onto the wire pane")
    assert surface.find("detailLogList").isVisible()
    surface.assert_quiet()


def test_the_three_row_colours_are_actually_DRAWN(surface):
    """A property can be accepted and rendered nowhere.

    Outbound is the half that explains the documented crash and a system
    message is the thing nobody here has ever seen, so both are coloured apart
    from ordinary inbound traffic — and a model test cannot say the delegate
    ever asked for the role. This counts pixels' worth of delegates in the live
    tree.
    """
    on_wire(surface)
    rows = descend(surface.find("detailWireList"),
                   lambda c: c.metaObject().className().startswith("QQuickText"))
    # `.name()`, not `str()`: a QML `color` crosses as a QColor whose repr is
    # `PySide6.QtGui.QColor.fromRgbF(1.000000, …)`, so a string comparison
    # against `#ff7f66` fails for the wrong reason and reads as a missing row.
    drawn = {row.property("color").name().lower()
             for row in rows if row.isVisible()}
    # NAMED, not counted. Three distinct colours would also be satisfied by a
    # binding that had drifted onto some other role — `Theme.coral` is what
    # outbound MEANS here and white is what a system message means, and those
    # two are the whole assertion.
    for meaning, colour in (("outbound", "#ff7f66"),
                            ("a system message", "#ffffff"),
                            ("ordinary inbound traffic", "#99908a")):
        assert colour in drawn, (
            f"nothing in the wire list is drawn as {meaning} ({colour}); it "
            f"draws {sorted(drawn)}")
    surface.assert_quiet()
