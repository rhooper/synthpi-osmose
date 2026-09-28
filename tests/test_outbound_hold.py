################################################################################
# test_outbound_hold.py — the second gate, and what `offline` adds on top.
#
# `midi.pause` and the control socket's `yield` are ONE mechanism with two
# doors — §9.1 of the design asked whether they were the same thing and this is
# where it was settled, by writing them. `offline` is that plus
# `Wiring.set_frozen`, which stops the TRANSLATION and not the engine.
#
# The hazard being tested is the one the clock master already caused once in
# this project: a sending path that does not consult the gate. Every path out of
# `Driver` is provoked here by name, because the failure mode is silent — a held
# instrument that is quietly still being written to looks exactly like a working
# one until the Osmose reboots itself.
################################################################################

import pytest

from osmose.core.driver import Driver
from osmose.params import loader


class FakeRouter:
    """Counts what would have gone on the wire, and holds no port open."""

    def __init__(self) -> None:
        self.sent: list = []

    def send(self, _port, messages) -> int:
        messages = list(messages)
        self.sent.extend(messages)
        return len(messages)

    def get(self, _port):
        return None

    def subscribe(self, _fn) -> None:
        pass

    def open_all(self) -> None:
        pass

    def close_all(self) -> None:
        pass

    def poll(self) -> None:
        pass


@pytest.fixture
def param():
    """A real parameter with a channel-1 CC form, off the shipped map."""
    param_map = loader.load()
    for candidate in param_map.params:
        if candidate.midi.kind == "cc" and candidate.midi.cc is not None:
            return candidate
    raise AssertionError("the parameter map has no CC parameter")


@pytest.fixture
def driver():
    return Driver(FakeRouter())


def test_the_hold_starts_released(driver):
    assert driver.outbound_hold.held is False
    assert driver.silent is False


def test_the_hold_is_NOT_the_recall_gate(driver):
    """Two objects, both consulted, neither able to release the other. The
    recall gate is opened by a dump ARRIVING, which is not what `the remote
    control has the instrument` means — see `OutboundHold`."""
    driver.outbound_hold.hold()
    driver.recall_gate.close()
    driver.open_gate()                       # what a dump landing does
    assert driver.recall_gate.closed is False
    assert driver.outbound_hold.held is True
    assert driver.silent is True


@pytest.mark.parametrize("close_which", ["gate", "hold"])
def test_either_reason_makes_the_driver_silent(driver, close_which):
    """ONE READING SITE PER SENDING PATH: a second reason to be quiet had to
    arrive as a widening of the question every path already asks."""
    if close_which == "gate":
        driver.recall_gate.close()
    else:
        driver.outbound_hold.hold()
    assert driver.silent is True


# ── Every path out of Driver, by name ─────────────────────────────────────────


def test_send_puts_nothing_on_the_wire_while_held(driver):
    driver.outbound_hold.hold()
    assert driver.send([[0xB0, 1, 2]]) == 0
    assert driver.router.sent == []


def test_the_clock_pulse_is_covered_because_it_goes_through_send(driver):
    """The clock master is this file's cautionary tale: its pulse timer is
    separate from the flush, so nothing gating the flush applied to it and it
    pushed 48 messages a second straight through every recall. It sends via
    `Driver.send`, so it is held by construction — which is the point of not
    having a second sending path."""
    driver.outbound_hold.hold()
    assert driver.send([[0xF8]] * 24) == 0
    assert driver.router.sent == []


def test_a_queued_change_is_HELD_and_not_dropped(driver, param):
    """`midi.resume` releases what was already queued rather than discarding
    a session's worth of knob movements."""
    driver.outbound_hold.hold()
    driver.set(param, param.lo + 1)
    assert driver.tick(0.0) == 0
    assert driver.router.sent == []
    assert param.id in driver.pending           # still there

    driver.outbound_hold.release()
    assert driver.tick(1.0) > 0
    assert driver.router.sent


def test_flush_now_queues_rather_than_sending_while_held(driver, param):
    """A discrete choice waits too, and is not lost — the same treatment the
    recall gate already gives it."""
    driver.outbound_hold.hold()
    assert driver.flush_now(param, param.lo + 1) == 0
    assert driver.router.sent == []
    assert param.id in driver.pending


def test_a_read_is_refused_while_held(driver, param):
    """A read goes through `send`, which is where the gate lives — so the CC
    sweep stops for the hold without knowing the hold exists."""
    driver.outbound_hold.hold()
    assert driver.read(param) is False
    assert driver.router.sent == []


def test_a_dump_request_is_refused_while_held(driver):
    driver.outbound_hold.hold()
    driver.request_dump()
    assert driver.router.sent == []


def test_enable_change_reports_is_refused_while_held(driver):
    driver.outbound_hold.hold()
    assert driver.enable_change_reports() is False
    assert driver.router.sent == []


def test_a_PRESET_CHANGE_is_refused_while_held(driver):
    """THE ONE PLACE THE TWO GATES DIFFER. `select_preset` deliberately goes
    out through a CLOSED recall gate — changing your mind mid-load is a person
    at the panel and must stay possible — and the hold is NOT that exception:
    a remote client holding `yield` has said the panel is not the one
    driving."""
    driver.recall_gate.close()
    assert driver.select_preset(30, 7) > 0        # the gate's exemption, intact
    driver.router.sent.clear()

    driver.outbound_hold.hold()
    assert driver.select_preset(30, 8) == 0
    assert driver.router.sent == []


def test_releasing_the_hold_does_not_open_the_recall_gate(driver):
    """...and the other direction, because two flags that can clear each other
    are one flag with a bug in it."""
    driver.recall_gate.close()
    driver.outbound_hold.hold()
    driver.outbound_hold.release()
    assert driver.recall_gate.closed is True
    assert driver.silent is True
