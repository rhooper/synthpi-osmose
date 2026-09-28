################################################################################
# test_proxy_flag.py — `--proxy`/`--proxy-socket`'s pure resolution logic.
#
# `resolve_proxy` is validated BEFORE the shell is built (same reason
# `resolve_control_tcp` is, though that one has no direct test of its own —
# this file is the first). NO NETWORK, NO QT: `resolve_proxy` only parses
# args and reads a token file; the actual connect happens later, inside
# `core.driver.build_router`, and is `test_proxy_transport.py`'s subject.
################################################################################

import stat
from types import SimpleNamespace

import pytest

from osmose.control import auth as control_auth
from osmose.qt.app import resolve_proxy


def _args(**over):
    base = {"proxy": None, "proxy_socket": None, "no_midi": False, "serial": None}
    base.update(over)
    return SimpleNamespace(**base)


def test_neither_flag_resolves_to_all_none():
    assert resolve_proxy(_args()) == (None, None, None)


def test_proxy_and_proxy_socket_together_is_refused():
    with pytest.raises(ValueError, match="not both"):
        resolve_proxy(_args(proxy="synthpi.local:5510", proxy_socket="/tmp/x"))


def test_proxy_needs_a_colon_not_a_bare_port():
    """Unlike `--control-tcp`'s bind address, a bare port has no sensible
    default host for something that CONNECTS OUT."""
    with pytest.raises(ValueError, match="HOST:PORT"):
        resolve_proxy(_args(proxy="5510"))


def test_proxy_port_must_be_digits():
    with pytest.raises(ValueError, match="not HOST:PORT"):
        resolve_proxy(_args(proxy="synthpi.local:not-a-port"))


def test_proxy_conflicts_with_no_midi():
    with pytest.raises(ValueError, match="combine"):
        resolve_proxy(_args(proxy="synthpi.local:5510", no_midi=True))


def test_proxy_conflicts_with_serial():
    with pytest.raises(ValueError, match="combine"):
        resolve_proxy(_args(proxy="synthpi.local:5510", serial="/dev/ttyAMA0"))


def test_proxy_socket_conflicts_with_no_midi_too():
    with pytest.raises(ValueError, match="combine"):
        resolve_proxy(_args(proxy_socket="/tmp/osmose.ctl", no_midi=True))


def test_proxy_socket_needs_no_token_and_returns_the_path_verbatim():
    assert resolve_proxy(_args(proxy_socket="/tmp/osmose.ctl")) == (
        None, "/tmp/osmose.ctl", None)


def test_proxy_reads_the_SAME_token_file_control_tcp_uses(tmp_path, monkeypatch):
    token_file = tmp_path / "control.token"
    token_file.write_text("deadbeefcafe")
    token_file.chmod(stat.S_IRUSR | stat.S_IWUSR)
    monkeypatch.setattr(control_auth, "token_path", lambda: token_file)

    proxy_tcp, proxy_socket, token = resolve_proxy(
        _args(proxy="synthpi.local:5510"))
    assert proxy_tcp == ("synthpi.local", 5510)
    assert proxy_socket is None
    assert token == "deadbeefcafe"


def test_proxy_with_no_token_file_is_a_TokenError(tmp_path, monkeypatch):
    monkeypatch.setattr(control_auth, "token_path",
                        lambda: tmp_path / "absent.token")
    with pytest.raises(control_auth.TokenError):
        resolve_proxy(_args(proxy="synthpi.local:5510"))
