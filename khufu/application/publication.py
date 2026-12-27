"""Publish sanitized diagnostics independently of application outcomes.

Serialize before offering a record to the DiagnosticSink port. The caller
retains the original outcome and owns the adapter's lifetime.
"""

import contextlib
import typing as typ

from khufu.application.diagnostics import serialize

if typ.TYPE_CHECKING:
    from khufu.application.diagnostics import Event
    from khufu.ports.diagnostics import DiagnosticSink


def publish_diagnostic[T](
    outcome: T, event: Event, sink: DiagnosticSink, *, credentials: tuple[str, ...] = ()
) -> tuple[T, bool]:
    """Offer one safe diagnostic and report whether the sink accepted it.

    Returns
    -------
    tuple[T, bool]
        The original outcome and enqueue status. A rejected or invalid event
        reports false. Acceptance does not guarantee delivery.

    Examples
    --------
    >>> from khufu.application.diagnostics import Event
    >>> class Offline:
    ...     def emit(self, message: str) -> bool:
    ...         return False
    >>> publish_diagnostic(7, Event("failed", {}), Offline())
    (7, False)
    """
    # Never stringify a diagnostic failure. Interrupts still reach the caller.
    with contextlib.suppress(Exception):
        return outcome, sink.emit(serialize(event, credentials))
    return outcome, False
