"""Publish sanitized diagnostics independently of application outcomes.

Serialize before offering a record to the DiagnosticSink port. The caller
retains the original outcome and owns the adapter's lifetime.
"""

import contextlib
import enum
import typing as typ

from khufu.application.diagnostics import serialize

if typ.TYPE_CHECKING:
    from khufu.application.diagnostics import Event
    from khufu.ports.diagnostics import DiagnosticSink


class Publication(enum.Enum):
    """Say how far one diagnostic travelled. Compare members explicitly.

    Examples
    --------
    >>> Publication.REJECTED is Publication.ACCEPTED
    False
    """

    ACCEPTED = enum.auto()
    """The sink queued the record. This does not guarantee delivery."""
    INVALID_EVENT = enum.auto()
    """The event was unsupported or could not be made safe. Nothing was sent."""
    REJECTED = enum.auto()
    """The sink declined the record or raised an exception."""


def publish_diagnostic[T](
    outcome: T, event: Event, sink: DiagnosticSink, *, credentials: tuple[str, ...] = ()
) -> tuple[T, Publication]:
    """Offer one safe diagnostic and report whether the sink accepted it.

    Returns
    -------
    tuple[T, Publication]
        The original outcome, and where publication stopped.

    Examples
    --------
    >>> from khufu.application.diagnostics import Event
    >>> class Offline:
    ...     def emit(self, message: str) -> bool:
    ...         return False
    >>> publish_diagnostic(7, Event("failed", {}), Offline())
    (7, <Publication.REJECTED: 3>)
    """
    # Never stringify a diagnostic failure. Interrupts still reach the caller.
    record = None
    with contextlib.suppress(Exception):
        record = serialize(event, credentials)
    if record is None:
        return outcome, Publication.INVALID_EVENT
    accepted = False
    with contextlib.suppress(Exception):
        accepted = sink.emit(record)
    return outcome, Publication.ACCEPTED if accepted else Publication.REJECTED
