"""Bind a loopback listener to the exact supervised forward that created it."""

import dataclasses as dc
import typing as typ

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest

_FIRST_HIGH_PORT = 1024
_LAST_PORT = 65535


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Forward:
    """Authenticated target and invocation, with named target ports resolved."""

    environment: Digest
    service: Digest
    generation: int
    pod: Digest
    target_port: int
    invocation: Digest


@dc.dataclass(frozen=True, slots=True, kw_only=True)
class Listener:
    """Independent supervisor observation of the socket owner and its target."""

    forward: Forward
    address: str
    port: int
    live: bool
    cancelled: bool = False


@dc.dataclass(frozen=True, slots=True)
class Record:
    """Public allocation bound to private ownership evidence."""

    forward: Forward
    port: int


def may_stop(record: Record, current: Listener) -> bool:
    """Recheck the current owner before stopping a supervised forward.

    Returns
    -------
    bool
        False after a replacement, even if the kernel reused the same port.
    """
    return all((
        record.forward == current.forward,
        current.live is True,
        current.cancelled is False,
        current.address == "127.0.0.1",
        record.port == current.port,
        type(current.port) is int,
        _FIRST_HIGH_PORT <= current.port <= _LAST_PORT,
        1 <= current.forward.target_port <= _LAST_PORT,
    ))


def admit(
    plan: Forward, ports: tuple[int, int] | None, current: Listener | None
) -> Record | None:
    """Require independent, current evidence after kubectl announces its ports.

    Returns
    -------
    Record | None
        For example, admit(plan, ports, None) cannot publish the endpoint.
    """
    if current is None or ports != (current.port, plan.target_port):
        return None
    record = Record(plan, current.port)
    return record if may_stop(record, current) else None
