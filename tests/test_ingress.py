"""Verify explicit ingress identity, lock binding and real loopback requests."""

import dataclasses as dc
import socket
import threading
import typing as typ
from http.client import parse_headers
from pathlib import Path

import hypothesis as hp
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenario, then, when

from khufu.adapters.ingress import probe
from khufu.application.ingress import plan_ingress
from khufu.platform.lock import PlatformLock

_SOURCE = (Path(__file__).parent / "fixtures/platform/unqualified.toml").read_bytes()
_CHART = b"""
[traefik.chart]
repository = "https://example.invalid/synthetic/chart"
revision = "1111111111111111111111111111111111111111"
sha256 = "2222222222222222222222222222222222222222222222222222222222222222"
version = "1.0.0"
kube_version = ""
"""
_IMAGE = _CHART.replace(b".chart", b".image").replace(
    b'kube_version = ""', b'image = "example.invalid/synthetic/traefik"'
)
_LOCK = PlatformLock(_SOURCE + _CHART + _IMAGE)
_SCOPE = "a" * 64
_PLAN = plan_ingress(_LOCK, _SCOPE, ("episodic", "ghillie"), requested=True)


@scenario("features/ingress.feature", "Disabled routing")
def test_disabled() -> None:
    """An absent capability has no implicit success."""


@given("ingress was not requested", target_fixture="requested")
def _disabled() -> bool:
    """Return the disabled flag.

    Returns
    -------
    bool
        False to request no routes.
    """
    return False


@when("the application is planned", target_fixture="disabled")
def _plan(requested: typ.Literal[False]) -> object:
    """Use a candidate without optional pins.

    Returns
    -------
    object
        The coverage decision.
    """
    return plan_ingress(
        PlatformLock(_SOURCE), _SCOPE, ("ghillie",), requested=requested
    )


@then("coverage is not_requested and there is no route")
def _check(disabled: object) -> None:
    """Assert no active route."""
    assert disabled == "not_requested", "Disabled ingress must have no plan"


@pytest.mark.parametrize("extra", [_CHART, _IMAGE, _CHART + _IMAGE + b'other = "x"'])
def test_partial(extra: bytes) -> None:
    """Reject missing siblings and extra fields."""
    with pytest.raises(ValueError, match="INVALID_PLATFORM_LOCK"):
        PlatformLock(_SOURCE + extra)


def test_pins() -> None:
    """An installation needs both identities and cannot inherit a changed pin."""
    with pytest.raises(ValueError, match="pin"):
        plan_ingress(PlatformLock(_SOURCE), _SCOPE, ("ghillie",), requested=True)
    changed = PlatformLock(_SOURCE + _CHART + _IMAGE.replace(b"2222", b"3333"))
    assert changed.digest != _LOCK.digest, "Image omitted from canonical bytes"
    assert not isinstance(_PLAN, str), "Missing active ingress"
    assert _PLAN.image == "example.invalid/synthetic/traefik@sha256:" + "2" * 64, (
        "Wrong image"
    )
    assert _PLAN.chart == "2" * 64, "Wrong chart"


@pytest.mark.parametrize("apps", [(), ("",), ("a.b",), ("a", "a"), ("A",), ("a\r\nX",)])
def test_ambiguous(apps: tuple[str, ...]) -> None:
    """Refuse ambiguous labels before rendering."""
    with pytest.raises(ValueError, match="route"):
        plan_ingress(_LOCK, _SCOPE, apps, requested=True)


@hp.given(st.binary(min_size=32, max_size=32))
def test_isolation(scope: bytes) -> None:
    """Recover the complete frozen scope from each unique host."""
    plan = plan_ingress(_LOCK, scope.hex(), ("ghillie", "episodic"), requested=True)
    assert not isinstance(plan, str), "Missing active plan"
    assert len(set(plan.hosts)) == 2, "Shared host"
    for app, host in zip(("ghillie", "episodic"), plan.hosts, strict=True):
        assert host == f"{app}.{scope.hex()[:32]}.{scope.hex()[32:]}.test", "Wrong host"


@pytest.mark.parametrize("status", [200, 302, 404])
def test_probe(status: int) -> None:
    """Check the wire Host and refuse redirects and wrong bindings."""
    assert not isinstance(_PLAN, str), "Missing active plan"
    calls: list[tuple[bytes, str | None]] = []

    def respond() -> None:
        """Observe one request without relying on HTTP handler dispatch."""
        client, _ = server.accept()
        with client, client.makefile("rb") as stream:
            client.settimeout(3)
            calls.append((stream.readline(), parse_headers(stream).get("Host")))
            client.sendall(
                f"HTTP/1.1 {status} Result\r\nContent-Length: 0\r\n\r\n".encode()
            )

    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(3)
        thread = threading.Thread(target=respond)
        thread.start()
        healthy = probe(_PLAN.hosts[1], server.getsockname()[1], "/ready")
        thread.join(timeout=5)
    assert calls == [(b"GET /ready HTTP/1.1\r\n", _PLAN.hosts[1])], "Host or path drift"
    assert healthy == (status == 200), "Accepted the wrong status"


def test_observations() -> None:
    """A missing or extra route must not be hidden by set conversion."""
    assert not isinstance(_PLAN, str), "Missing active plan"
    routes = tuple(("traefik", h) for h in _PLAN.hosts)
    _PLAN.verify(_PLAN.chart, _PLAN.image, routes[::-1])
    for changed in (
        (),
        routes[:1],
        routes * 2,
        (("", ""), *routes),
        (("other", routes[0][1]), routes[1]),
    ):
        with pytest.raises(ValueError, match="route"):
            _PLAN.verify(_PLAN.chart, _PLAN.image, changed)
    for pin in (dc.replace(_PLAN, chart="other"), dc.replace(_PLAN, image="other")):
        with pytest.raises(ValueError, match="pin"):
            _PLAN.verify(pin.chart, pin.image, routes)


@pytest.mark.parametrize(
    ("port", "path"), [(0, "/"), (65536, "/"), (8080, "//other"), (8080, "/\r\n")]
)
def test_bad_probe(port: int, path: str) -> None:
    """Refuse invalid loopback inputs before a network effect."""
    assert not isinstance(_PLAN, str), "Missing active ingress"
    with pytest.raises(ValueError, match="Invalid ingress"):
        probe(_PLAN.hosts[0], port, path)
