"""Require a matching, live loopback listener before endpoint publication."""

import dataclasses as dc
import socket

import hypothesis as hyp
import pytest
from hypothesis import strategies as st
from pytest_bdd import given, scenarios, then, when

from khufu.adapters import commands
from khufu.adapters.forwarding import announcement
from khufu.domain.endpoints import Forward, Listener, Record, admit, may_stop
from khufu.domain.ledger import Digest

scenarios("features/endpoints.feature")
_TARGET = commands.ClusterTarget("/private/config", "kind-preview")
_OTHER = Digest.of(b"other")
_LINE = b"Forwarding from 127.0.0.1:39001 -> 8080\n"
_PORT = 39001


@given("a planned forward", target_fixture="plan")
def planned() -> Forward:
    """Resolve a named service target port before starting the process.

    Returns
    -------
    Forward
        The intended environment, service generation and worker.
    """
    return Forward(
        environment=Digest.of(b"preview"),
        service=Digest.of(b"service-uid"),
        generation=2,
        pod=Digest.of(b"pod-uid"),
        target_port=8080,
        invocation=Digest.of(b"worker"),
    )


def _listener(plan: Forward) -> Listener:
    """Observe the planned socket at the persistence boundary.

    Returns
    -------
    Listener
        The matching live observation.
    """
    return Listener(forward=plan, address="127.0.0.1", port=_PORT, live=True)


@when("its worker confirms a listening loopback socket", target_fixture="receipt")
def confirmed(plan: Forward) -> Record | None:
    """Combine the announcement with a current observation.

    Returns
    -------
    Record | None
        The decision for a matching listener.
    """
    return admit(plan, announcement((_LINE,)), _listener(plan))


@then("the allocated port can be recorded")
def published(receipt: Record | None, plan: Forward) -> None:
    """Record the exact worker and allocated port."""
    assert receipt == Record(plan, _PORT), "Wrong endpoint receipt"


@when("a different worker owns the socket", target_fixture="receipt")
def foreign(plan: Forward) -> Record | None:
    """Substitute only the invocation identity.

    Returns
    -------
    Record | None
        The decision after another process took the port.
    """
    replacement = dc.replace(plan, invocation=_OTHER)
    return admit(plan, announcement((_LINE,)), _listener(replacement))


@then("the port is withheld")
def withheld(receipt: Record | None) -> None:
    """No receipt for a foreign socket."""
    assert receipt is None, "Claimed another worker's socket"


@pytest.mark.parametrize("name", ["episodic", "ghillie"])
def test_forward_vector(name: str) -> None:
    """Request allocation on one address against the explicit context."""
    command = commands.forward_service(_TARGET, name, name, 80)
    expected = (
        "port-forward",
        "--address",
        "127.0.0.1",
        f"service/{name}",
        ":80",
        "--namespace",
        name,
        "--kubeconfig",
        _TARGET.kubeconfig,
        "--context",
        _TARGET.context,
    )
    assert command.program == "kubectl", "Changed forward executable"
    assert command.argv == expected, "Unsafe forwarding arguments"


@pytest.mark.parametrize("port", [0, -1, 65536, True])
def test_bad_port(port: int) -> None:
    """Port zero is only permitted for local allocation."""
    with pytest.raises(ValueError, match="port"):
        commands.forward_service(_TARGET, "app", "api", port)


def test_bad_service() -> None:
    """Service names must not introduce flags."""
    with pytest.raises(ValueError, match="service"):
        commands.forward_service(_TARGET, "app", "--address", 80)


@pytest.mark.parametrize("offset", list(range(len(_LINE) + 1)))
def test_fragmentation(offset: int) -> None:
    """Every two-read partition produces the same observation."""
    parts = (_LINE[:offset], _LINE[offset:])
    assert announcement(parts) == (_PORT, 8080), "Read split changed ports"


@pytest.mark.parametrize(
    "line",
    [
        b"",
        _LINE[:-1],
        _LINE * 2,
        b"x" * 256,
        _LINE.replace(b"127.0.0.1", b"[::1]"),
        _LINE.replace(b"127.0.0.1", b"0.0.0.0"),
        _LINE + b"partial",
    ],
)
def test_frame(line: bytes) -> None:
    """Truncation, duplication and alternate addresses fail closed."""
    assert announcement((line,)) is None, "Ambiguous startup output accepted"


@hyp.example(1023)
@hyp.example(1024)
@hyp.example(65535)
@hyp.example(65536)
@hyp.given(st.integers(min_value=0, max_value=70000))
def test_port_range(port: int) -> None:
    """Only non-privileged TCP ports may be recorded."""
    plan = planned()
    observed = dc.replace(_listener(plan), port=port)
    receipt = admit(plan, (port, plan.target_port), observed)
    valid = 1024 <= port <= 65535
    assert (receipt is not None) == valid, "Invalid local port admission"


def test_recheck() -> None:
    """Stale evidence cannot publish or stop a replacement."""
    plan = planned()
    live = _listener(plan)
    receipt = confirmed(plan)
    assert receipt is not None, "Missing control receipt"
    assert may_stop(receipt, live), "Refused own worker"
    ports = announcement((_LINE,))
    assert admit(plan, ports, None) is None, "Accepted output alone"
    assert admit(plan, None, live) is None, "Missing frame passed"
    assert admit(plan, (_PORT, 80), live) is None, "Service port used as target"
    for changed in (
        dc.replace(live, live=False),
        dc.replace(live, cancelled=True),
        dc.replace(live, address="::1"),
        dc.replace(live, port=_PORT + 1),
        *(
            _listener(dc.replace(plan, **change))
            for change in (
                {"pod": _OTHER},
                {"service": _OTHER},
                {"environment": _OTHER},
                {"invocation": _OTHER},
                {"generation": 3},
                {"target_port": 80},
            )
        ),
    ):
        assert admit(plan, ports, changed) is None, "Stale listener published"
        assert not may_stop(receipt, changed), "Stopped foreign listener"


def test_real_allocation() -> None:
    """Use a real kernel-allocated socket with controlled worker evidence."""
    plan = planned()
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        address, port = listener.getsockname()
        observed = dc.replace(_listener(plan), address=address, port=port)
        frame = f"Forwarding from {address}:{port} -> 8080\n".encode()
        receipt = admit(plan, announcement((frame,)), observed)
        assert receipt == Record(plan, port), "Lost allocated listener"
