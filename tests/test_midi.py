################################################################################
# test_midi.py — port matching and the router's safety rules.
# No hardware, no Qt.
#
# v1's file also covered the DRIVER — parameter-to-wire, coalescing, the
# unsolicited-dump gate. Those drive device/osmose.py, which the v2 package
# does not carry yet; they come across with it and not before, so that they
# test the driver that ships rather than a copy of the one that does not.
################################################################################

import mido
import pytest

from osmose.params import loader
from osmose.wire.ports import OSMOSE_HAKEN, PortSpec, PortWatcher, alsa_subport
from osmose.wire.router import Router, is_editor_channel, is_forbidden_outbound
from osmose.wire.transport import NullTransport

# The router key for the Osmose's sound-engine port. v1 imported this from
# device/osmose.py, which is not carried yet — and a Router key is just a
# string it hands back untouched, so defining it here tests exactly what it
# tested there. It moves to wherever the driver lands.
HAKEN = "haken"

# Real port names, copied from the hardware rather than invented.
LINUX_PORTS = [
    "Midi Through:Midi Through Port-0 14:0",
    "Osmose:Osmose  20:0",
    "Osmose:Osmose  20:1",
]
MACOS_PORTS = ["Osmose Play", "Osmose Haken"]


class FakeTransport(NullTransport):
    """A transport that is open and records what it was given."""

    def __init__(self, label="fake"):
        super().__init__()
        self.label = label
        self._open = True
        self.inbox: list[mido.Message] = []

    @property
    def is_open(self):
        return self._open

    def open(self):
        self._open = True
        return True

    def close(self):
        self._open = False

    def poll(self):
        got, self.inbox = self.inbox, []
        return got


@pytest.fixture
def param_map():
    return loader.load()


# ── Port identification ───────────────────────────────────────────────────────

def test_alsa_subport_parsing():
    assert alsa_subport("Osmose:Osmose  20:1") == 1
    assert alsa_subport("Osmose:Osmose  20:0") == 0
    assert alsa_subport("Osmose Haken") is None


def test_picks_subport_1_on_linux():
    """Both Osmose ports share a name; only the sub-port tells them apart.

    Port 0 is the keyboard's output and never reaches the sound engine, so
    getting this wrong means control data goes somewhere silent.
    """
    assert OSMOSE_HAKEN.match(LINUX_PORTS) == "Osmose:Osmose  20:1"


def test_prefers_the_named_port_on_macos():
    assert OSMOSE_HAKEN.match(MACOS_PORTS) == "Osmose Haken"


def test_client_number_is_not_matched_on():
    """ALSA client numbers shift on re-enumeration; only the sub-port is stable."""
    renumbered = [n.replace("20:", "31:") for n in LINUX_PORTS]
    assert OSMOSE_HAKEN.match(renumbered) == "Osmose:Osmose  31:1"


def test_no_match_when_absent():
    assert OSMOSE_HAKEN.match(["Midi Through:Midi Through Port-0 14:0"]) is None
    assert OSMOSE_HAKEN.match([]) is None


def test_refuses_to_guess_between_ambiguous_ports():
    """Two same-named ports and no way to tell them apart: send nothing."""
    spec = PortSpec(contains="Osmose", subport=1)
    assert spec.match(["Osmose", "Osmose"]) is None


def test_watcher_reports_changes():
    watcher = PortWatcher(OSMOSE_HAKEN)
    assert watcher.check(LINUX_PORTS) == ("Osmose:Osmose  20:1", True)
    assert watcher.check(LINUX_PORTS)[1] is False      # steady
    assert watcher.check([]) == (None, True)           # unplugged
    assert watcher.check([])[1] is False


# ── Router safety ─────────────────────────────────────────────────────────────

def test_cc117_is_never_sent():
    """Sending the DSP ping silently disables local control on the Osmose."""
    router = Router()
    fake = FakeTransport()
    router.add(HAKEN, fake)

    ping = mido.Message("control_change", channel=0, control=117, value=1)
    assert router.send(HAKEN, [ping]) == 0
    assert fake.sent == []
    assert router.blocked_count == 1


def test_cc117_blocked_even_amongst_valid_messages():
    router = Router()
    fake = FakeTransport()
    router.add(HAKEN, fake)

    ok = mido.Message("control_change", channel=0, control=12, value=64)
    ping = mido.Message("control_change", channel=0, control=117, value=1)
    assert router.send(HAKEN, [ok, ping, ok]) == 2
    assert all(m.control != 117 for m in fake.sent)


def test_forbidden_predicate():
    assert is_forbidden_outbound(mido.Message("control_change", control=117, value=0))
    assert not is_forbidden_outbound(mido.Message("control_change", control=12, value=0))


def test_cc114_is_never_sent_because_rx_is_a_mode_switch():
    """`cc_txUsg_rxDis` is one number with two meanings by direction: what the
    DSP transmits is processing usage (the header bar reads it), what it
    RECEIVES selects a utility sensor-display mode — so the reading is
    read-only by construction, and the refusal is on every channel, the 117
    precedent. A probe bypassing the router really would send it; this is the
    gate for everything that does not."""
    router = Router()
    fake = FakeTransport()
    router.add(HAKEN, fake)

    for channel in (0, 15):        # ch1 (the macro m43/m85) and ch16 alike
        usage = mido.Message("control_change", channel=channel,
                             control=114, value=52)
        assert router.send(HAKEN, [usage]) == 0
    assert fake.sent == []
    assert router.blocked_count == 2


def test_editor_channels_identified():
    for channel in (14, 15):          # human channels 15 and 16
        assert is_editor_channel(mido.Message("control_change", channel=channel,
                                              control=56, value=20))
    assert not is_editor_channel(mido.Message("control_change", channel=0,
                                              control=12, value=1))


def test_forward_drops_editor_traffic_and_pings():
    router = Router()
    src, dst = FakeTransport("a"), FakeTransport("b")
    router.add("a", src)
    router.add("b", dst)

    traffic = [
        mido.Message("control_change", channel=0, control=12, value=1),    # keep
        mido.Message("control_change", channel=15, control=56, value=20),  # ch16
        mido.Message("control_change", channel=0, control=117, value=1),   # ping
    ]
    assert router.forward("a", "b", traffic) == 1
    assert [m.control for m in dst.sent] == [12]


def test_send_to_closed_transport_is_a_noop():
    router = Router()
    fake = FakeTransport()
    fake.close()
    router.add(HAKEN, fake)
    assert router.send(HAKEN, [mido.Message("control_change", control=12, value=1)]) == 0


def test_send_to_unknown_transport_is_a_noop():
    assert Router().send("nope", [mido.Message("control_change", control=12, value=1)]) == 0


def test_poll_fans_out_to_listeners():
    router = Router()
    fake = FakeTransport()
    router.add(HAKEN, fake)
    seen = []
    router.subscribe(lambda m, k: seen.append((m.control, k)))

    fake.inbox = [mido.Message("control_change", channel=0, control=117, value=1)]
    router.poll()
    assert seen == [(117, HAKEN)]



# ── FX page ordering ──────────────────────────────────────────────────────────

def test_fx_mix_comes_before_the_dials(param_map):
    """The Osmose's own screen lists Mix first for every algorithm, and this
    panel sits next to that screen — reading the same way matters more than
    matching CC numbering."""
    order = [p.id for p in param_map.for_page("fx")]
    assert order.index("fx_mix") < order.index("fx_dial_1")


def test_fx_algorithm_still_leads_the_page(param_map):
    order = [p.id for p in param_map.for_page("fx")]
    assert order[0] == "fx_algorithm"


def test_reordering_did_not_change_any_wire_address(param_map):
    """Page order is presentation only; the CCs must be untouched."""
    assert param_map.by_id("fx_mix").midi.cc == 24
    assert [param_map.by_id(f"fx_dial_{n}").midi.cc for n in range(1, 7)] == \
        [20, 21, 22, 23, 95, 96]


# ── What counts as "somebody is playing" ─────────────────────────────────────
# The surface opens the Osmose's ports to know it is not idle, so it does not
# dim and screensaver over the controls for the sound under someone's hands.
# The discriminator is the MESSAGE TYPE, not the port — which port the keyboard
# reaches us on is a setting on the instrument, so naming one here would bake a
# menu into the code.

from osmose.wire.backend_usb import is_performance  # noqa: E402


def test_notes_and_expression_count_as_playing():
    for status, what in ((0x90, "note on"), (0x80, "note off"),
                         (0xE3, "pitch bend on an MPE channel"),
                         (0xD5, "channel pressure"), (0xA0, "poly pressure")):
        assert is_performance(status), f"{what} does not count as playing"


def test_a_config_dump_does_not_count_as_playing():
    """THE case that matters. A dump is hundreds of channel-16 CCs and poly key
    pressures, and the idle poll asks for one every ten seconds — so if this
    counted, the panel would never dim at all."""
    for status, what in ((0xBF, "ch16 CC — ccStream and friends"),
                         (0xAF, "ch16 poly pressure — the sData carrier"),
                         (0xCF, "ch16 program change — the dump terminator"),
                         (0xB0, "ch1 CC — a macro the app itself just sent")):
        assert not is_performance(status), f"{what} would be read as playing"


def test_poly_pressure_is_split_by_channel_alone():
    """0xA0 is the awkward one: per-note aftertouch from a keyboard AND the
    Haken protocol's bulk-data carrier share a status nibble."""
    assert is_performance(0xA0), "poly pressure on channel 1 is a keyboard"
    assert not is_performance(0xAF), "poly pressure on channel 16 is sData"


# ── ...and now driven by BOTH kinds of real capture, on BOTH ports ────────────
#
# Everything above is constructed status bytes, which is the right way to cover
# a predicate and has the blind spot this project keeps rediscovering: it can
# only be as true as the belief that built it. Both halves of the claim now
# have real bytes behind them, and they come off DIFFERENT WIRES — the
# conversations are Haken-port protocol, the performances are two ports x two
# modes — which is the whole point, since the predicate's promise is that it
# does not care which port a message arrived on.

def test_REAL_no_protocol_capture_contains_anything_that_reads_as_playing():
    """7,197 messages of pure protocol, and not one may count."""
    from . import corpus

    for scenario in corpus.scenarios():
        for _at, raw in corpus.load(scenario)["messages"]:
            assert not is_performance(raw[0]), \
                f"{scenario}: {raw[0]:#04x} would keep the panel awake"


def test_REAL_every_performance_reads_as_playing_ON_EITHER_PORT():
    """The other half, and it is not symmetrical with the one above.

    "Nothing false" and "enough true" are different assertions, and only the
    first has ever been made here. A predicate that returned False for
    everything would pass the protocol test perfectly — and the panel would
    then dim and screensaver over the controls while somebody was playing,
    which is the fault the whole mechanism exists to prevent.

    Driven per PORT because the two send different things: the play port in
    `classic MIDI` has no control change at all, so a predicate that had come
    to lean on CC 74 or `ccFracXYZ` would pass on the Haken port and fail
    silently on the other.
    """
    from . import corpus

    for scenario in corpus.performances():
        data = corpus.load(scenario)
        playing = sum(1 for _at, raw in data["messages"]
                      if is_performance(raw[0]))
        assert playing > 500, \
            f"{scenario} ({data['port']}): only {playing} messages read as playing"
