################################################################################
# paths.py — where the control socket goes, and why it is not /var/run.
#
# ─── THE CORRECTION THAT CAME FIRST ──────────────────────────────────────────
#
# The owner asked for `/var/run/osmose.ctl`. **This app cannot create that.**
# Read off the Pi 2026-08-05: `/var/run` is a symlink to `/run`, which is
# `drwxr-xr-x root root`, and the app runs as the login user (uid 1000) under
# lightdm. Binding a socket there needs root, which this app does not have and
# should not want.
#
# `install.sh` already does root work at install time, so the fix is one file —
# `deploy/pi/osmose-tmpfiles.conf`, installed to `/etc/tmpfiles.d/osmose.conf`:
#
#     d /run/osmose 0700 %OSMOSE_USER% %OSMOSE_USER% -   # install.sh fills the user in
#
# `systemd-tmpfiles` recreates that directory on every boot, which is the whole
# reason to use it rather than a `mkdir` in `session.sh`: `/run` is a tmpfs and
# does not survive a reboot.
#
# ─── THE FALLBACKS, IN ORDER ─────────────────────────────────────────────────
#
# Because a Mac has no `/run/osmose` and a Pi whose `install.sh` has not been
# re-run does not either. Each rule states WHICH it took, and the banner prints
# it: a socket nobody can find is the same as a socket that is not there, and
# this project has a standing rule that *missing* and *not yet stated* must not
# look alike.
#
# ─── THE BANNER LINE IS A CONTRACT, NOT A NICETY ─────────────────────────────
#
# `scripts/osmosectl.py` mirrors this PREDICATE — the same four
# candidates in the same order — and deliberately does NOT connect to "the
# first path that has a socket on it". That rule would reach a stale
# `$TMPDIR` socket left by an older run while the app listens on
# `/run/osmose`: silently, and looking exactly like success.
#
# The consequence is that **a `--socket PATH` the app was given cannot be
# derived by the client at all**. So the startup line is printed
# UNCONDITIONALLY, with the path verbatim, INCLUDING when the bind fails —
# saying why. A socket that failed to open and said nothing is the one state
# neither end can diagnose.
################################################################################

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

#: The appliance's answer, made by `systemd-tmpfiles` at boot.
RUN_DIR = Path("/run/osmose")

#: One name, in one place. A second spelling of it is a client that connects to
#: nothing and an app that says it is listening.
SOCKET_NAME = "osmose.ctl"

#: THE HARD CEILING ON A UNIX SOCKET PATH, and it is not a Qt limit — it is
#: `sun_path` in `struct sockaddr_un`, 104 bytes on macOS and 108 on Linux.
#: The shorter is used because a path that works on one machine and not the
#: other is worse than one that is refused on both.
#:
#: IT MATTERS BECAUSE THE FAILURE IS UNREADABLE. Qt answers a path one byte
#: over with `QLocalServer::listen: Name error` — no length, no path, no
#: mention of a limit — and this project's own test suite hit it immediately:
#: pytest's `tmp_path` on macOS is ~140 characters, so every socket test failed
#: at once with a message that reads like a permissions problem. `/run/osmose/
#: osmose.ctl` is 22, so the appliance is nowhere near it; a `--socket` under a
#: deep home directory can be.
SUN_PATH_MAX = 104


@dataclass(frozen=True)
class Endpoint:
    """A path and the RULE that produced it.

    `why` is the part the banner prints. Knowing the socket is at
    `/tmp/osmose-501.ctl` is half an answer; knowing it is there BECAUSE
    `/run/osmose` does not exist is the half that tells somebody whether to go
    and re-run `install.sh`.
    """

    path: Path
    why: str

    def __str__(self) -> str:
        return "%s (%s)" % (self.path, self.why)


def resolve_socket(explicit: str | Path | None = None, *,
                   env: dict | None = None,
                   run_dir: Path = RUN_DIR) -> Endpoint:
    """Where to bind, by the design's four rules, in order.

      1. `--socket PATH`, if given — always wins, never checked for
         writability, because somebody who names a path wants a failure that
         names that path rather than a silent fallback to somewhere else.
      2. `/run/osmose/osmose.ctl`, if the directory exists AND is writable.
         Both conditions: a directory `install.sh` made for a different user
         exists and cannot be bound in, and a bind failure at that point is
         reported by Qt as a bare `QLocalServer::listen: Permission denied`.
      3. `$XDG_RUNTIME_DIR/osmose.ctl` — a logged-in Linux user's own tmpfs.
      4. `$TMPDIR/osmose-$UID.ctl` — the Mac's answer. The uid is IN THE NAME
         because `/tmp` is shared: two users on one machine must not collide,
         and the first one there would otherwise own the socket the second
         cannot replace.
    """
    env = os.environ if env is None else env
    if explicit is not None:
        return Endpoint(Path(explicit).expanduser(), "asked for with --socket")
    if run_dir.is_dir() and os.access(run_dir, os.W_OK):
        return Endpoint(run_dir / SOCKET_NAME, "the appliance's own run dir")
    runtime = env.get("XDG_RUNTIME_DIR")
    if runtime and Path(runtime).is_dir():
        return Endpoint(Path(runtime) / SOCKET_NAME, "$XDG_RUNTIME_DIR")
    tmp = Path(env.get("TMPDIR") or tempfile.gettempdir())
    return Endpoint(tmp / ("osmose-%d.ctl" % os.getuid()),
                    "no /run/osmose — has install.sh been re-run?")


def too_long(path) -> str:
    """Why this path cannot be a unix socket, or "" if it can.

    A SENTENCE RATHER THAN A BOOLEAN, because the only useful form of this
    refusal is the one carrying both numbers: "116 bytes, ceiling 104" tells
    somebody to move the socket, where "too long" sends them to read a header
    file. Pure, so `tests/test_control_protocol.py` can provoke it with no
    socket anywhere.
    """
    encoded = str(path).encode("utf-8")
    if len(encoded) < SUN_PATH_MAX:
        return ""
    return ("%s is %d bytes and a unix socket path may be at most %d "
            "(sun_path in struct sockaddr_un). Qt reports this as `Name "
            "error` with no length in it — pass a shorter --socket."
            % (path, len(encoded), SUN_PATH_MAX - 1))


def parse_listen(spec: str, *, default_host: str = "127.0.0.1"
                 ) -> tuple[str, int]:
    """`5510` -> `("127.0.0.1", 5510)`; `0.0.0.0:5510` -> both, as written.

    THE BIND ADDRESS IS EXPLICIT, and the asymmetry is the point: a bare port
    binds loopback, so reaching the listener from the Mac takes somebody
    typing `0.0.0.0:5510`. Exposing an instrument to a network should be an
    act rather than a default.

    Raises `ValueError` naming what was not understood — this is parsed on the
    startup path and the only reader is a log line.
    """
    spec = spec.strip()
    if not spec:
        raise ValueError("--control-tcp needs a port, e.g. 5510 or "
                         "0.0.0.0:5510")
    host, _, port = spec.rpartition(":")
    host = host.strip("[]") or default_host
    if not port.isdigit():
        raise ValueError("--control-tcp: %r is not a port; write 5510 or "
                         "0.0.0.0:5510" % spec)
    number = int(port)
    # 0 IS ALLOWED AND MEANS "any free port", which is what the tests bind and
    # then read back off the server. It is useless on the appliance and
    # harmless there, where a port nobody can predict is a port nobody
    # connects to.
    if not 0 <= number <= 65535:
        raise ValueError("--control-tcp: port %d is outside 0..65535" % number)
    return host, number
