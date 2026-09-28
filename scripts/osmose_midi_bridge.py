#!/usr/bin/env python3
"""osmose_midi_bridge.py — expose a PROXIED Osmose as a virtual CoreMIDI
port pair on this Mac, so the REAL Haken Editor can open it like any other
local device.

    python3 scripts/osmose_midi_bridge.py --host synthpi.local --port 5510
    python3 scripts/osmose_midi_bridge.py --socket /tmp/tunnel.ctl
    python3 scripts/osmose_midi_bridge.py --host synthpi.local --name "Osmose Remote"

`--host`/`--port` needs ~/.osmose/control.token, the same file `osmosectl.py`
and `osmose.qt.app --proxy` read — copy it from the Pi once
(`~/.osmose/control.token`, mode 0600). `--socket` is a unix socket (an
`ssh -L` tunnel's local end, typically) and needs no token, matching every
other proxy-reaching tool in this project. Exactly one of the two.

WHAT THIS IS. `osmose.wire.proxy_transport.ProxyTransport` — the exact class
`osmose.qt.app --proxy` already uses to reach a remote app's Haken port
instead of local hardware — wired straight to a `mido` virtual port pair
instead of to this project's own `Router`/`Engine`. Nothing here is a second
implementation of the proxy protocol: this script is ~60 lines because
`ProxyTransport` already does the handshake, the batching and the
reconnection-free "just keep polling" contract.

WHY A VIRTUAL PORT AND NOT A SECOND APP. The real Haken Editor is the vendor's
own tool — it can WRITE a formula, this project's own panel never has and
never will (`docs/EAGANMATRIX_FORMULAS.md`) — and it only ever looks for a
CoreMIDI device by name. `mido`'s rtmidi backend can OPEN one
(`virtual=True`), which is a real CoreMIDI endpoint as far as every other
process on the machine is concerned, no IAC Driver setup needed. Once this is
running, "Osmose Proxy" (or `--name`) appears in the Haken Editor's own MIDI
port menus exactly as "Osmose:Osmose 28:1" does when the instrument is
plugged into this machine directly.

WHAT CLAIMS `yield`. `ProxyTransport.__init__` (via `connect_proxy`) sends
`midi.subscribe`, the SAME verb `osmose.qt.app --proxy` sends — so the
remote panel goes REMOTE for as long as this script runs, and its own local
writes stop, exactly as they do for a proxied Qt app. `Ctrl-C` releases it.

WHAT THIS DOES NOT DO. No decoding, no filtering, no rate limiting — every
byte that crosses the proxy in either direction crosses this bridge
unmodified. `osmosectl wire tail 60 -f` against the same host, run
alongside this, is the wire-level account of the same traffic; the Haken
Editor's own window is the other half nothing here can show.
"""
import argparse
import sys
import time
from pathlib import Path

import mido

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from osmose.control import auth as control_auth
from osmose.log import logger
from osmose.wire import proxy_transport
from osmose.wire.ports import OSMOSE_HAKEN

log = logger("wire")

#: osmosectl.py's own default — kept in step rather than re-guessed, since a
#: mismatch here is a silent "connection refused" a long way from this line.
DEFAULT_TCP_PORT = 5510

#: How often to drain the virtual IN port and the proxy's inbound queue.
#: `ProxyTransport` itself flushes outbound at 1/60s (`FLUSH_INTERVAL_S`);
#: polling faster than that buys nothing and busy-loops for no reason.
POLL_INTERVAL_S = 1 / 60


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Expose a proxied Osmose as a virtual CoreMIDI port "
                    "pair, so the real Haken Editor can reach it.")
    parser.add_argument("--host", metavar="HOST", default=None,
                        help="the remote app's host, e.g. synthpi.local — "
                             "TCP, needs ~/.osmose/control.token")
    parser.add_argument("--port", type=int, metavar="N",
                        default=DEFAULT_TCP_PORT,
                        help=f"the remote app's --control-tcp port "
                             f"(default {DEFAULT_TCP_PORT})")
    parser.add_argument("--socket", metavar="PATH", default=None,
                        help="a unix socket instead — an `ssh -L` tunnel's "
                             "local end, typically. No token needed")
    parser.add_argument("--token-file", type=Path, default=None,
                        help="where the TCP token lives (default "
                             f"{control_auth.token_path()})")
    parser.add_argument("--name", default="Osmose Proxy",
                        help="the virtual port's name, as it appears in "
                             "every other app's MIDI port list (default "
                             "'Osmose Proxy')")
    args = parser.parse_args()
    if bool(args.host) == bool(args.socket):
        parser.error("give exactly one of --host or --socket")
    return args


def connect(args: argparse.Namespace) -> proxy_transport.ProxyTransport:
    """The same two routes `osmose.qt.app --proxy`/`--proxy-socket` offer,
    because this script reaches the identical control socket they do."""
    if args.socket:
        return proxy_transport.connect_unix(
            args.socket, port_label=OSMOSE_HAKEN.label)
    token_path = args.token_file or control_auth.token_path()
    token = control_auth.read_token(token_path)
    return proxy_transport.connect_tcp(
        args.host, args.port, token=token, port_label=OSMOSE_HAKEN.label)


def main() -> int:
    args = parse_args()
    try:
        transport = connect(args)
    except (proxy_transport.ProxyError, control_auth.TokenError,
            OSError) as exc:
        print(f"could not connect: {exc}", file=sys.stderr)
        return 1

    # BOTH DIRECTIONS, ONE NAME — a virtual OUTPUT is what every OTHER
    # app sees as an INPUT source (this script writes the instrument's own
    # traffic there); a virtual INPUT is what every other app sees as an
    # OUTPUT destination (this script reads whatever the Haken Editor sends
    # there and forwards it). Two mido ports, one CoreMIDI-visible name,
    # exactly as the real device presents one name with an in and an out.
    try:
        to_editor = mido.open_output(args.name, virtual=True)
        from_editor = mido.open_input(args.name, virtual=True)
    except (OSError, RuntimeError) as exc:
        print(f"could not open a virtual port named {args.name!r}: {exc}",
              file=sys.stderr)
        transport.close()
        return 1

    where = args.socket or f"{args.host}:{args.port}"
    # NAMED HERE, NOT LEFT TO THE SENTENCE BELOW — `tests/test_probe_ports.py`
    # requires a print that LEADS with the literal word "port" for any script
    # that opens one, so a transcript can be read back later without knowing
    # this file's own prose. Same shape the probe scripts use.
    print(f"port bridge out : {args.name}   <- Haken Editor's own INPUT")
    print(f"port bridge in  : {args.name}   <- Haken Editor's own OUTPUT, "
          f"forwarded to {where}")
    print(f"bridging {where} <-> virtual port {args.name!r} "
          f"— Haken Editor can open it now. Ctrl-C to stop.")
    log.info("midi bridge: %s <-> %r", where, args.name)

    try:
        while transport.is_open:
            for message in transport.poll():
                to_editor.send(message)
            for message in from_editor.iter_pending():
                transport.send(message)
            time.sleep(POLL_INTERVAL_S)
        print("the remote app closed the connection", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nclosing.", file=sys.stderr)
        return 0
    finally:
        transport.close()
        to_editor.close()
        from_editor.close()


if __name__ == "__main__":
    raise SystemExit(main())
