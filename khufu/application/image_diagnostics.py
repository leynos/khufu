"""Offer bounded image failure classifications outside ledger transactions."""

import enum
import typing as typ

from khufu.application.diagnostics import Event
from khufu.application.publication import publish_diagnostic
from khufu.domain.jobs import State

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.supervision import Worker
    from khufu.ports.diagnostics import DiagnosticSink as DiagnosticSink


class Reason(enum.Enum):
    """Fixed operation and phase pairs without any client-provided strings."""

    PREFLIGHT_DRIFT = enum.auto()
    COMMAND_DRIFT = enum.auto()
    BUILD_EXIT = enum.auto()
    IDENTITY_UNAVAILABLE = enum.auto()
    IDENTITY_MISMATCH = enum.auto()
    UNRESOLVED = enum.auto()
    STAGE_REFUSED = enum.auto()
    EXPORT = enum.auto()
    LOAD = enum.auto()
    RELEASE = enum.auto()
    CLEANUP_UNRESOLVED = enum.auto()


_BOUNDARY = {
    Reason.PREFLIGHT_DRIFT: ("build", "preflight"),
    Reason.COMMAND_DRIFT: ("build", "dispatching"),
    Reason.BUILD_EXIT: ("build", "failed"),
    Reason.IDENTITY_UNAVAILABLE: ("build", "inspection"),
    Reason.IDENTITY_MISMATCH: ("build", "inspection"),
    Reason.UNRESOLVED: ("recover", "indeterminate"),
    Reason.STAGE_REFUSED: ("stage", "staging"),
    Reason.EXPORT: ("archive", "export"),
    Reason.LOAD: ("archive", "load"),
    Reason.RELEASE: ("archive", "release"),
    Reason.CLEANUP_UNRESOLVED: ("archive", "recovery"),
}
_MAX_EXIT_CODE = 255


def report(
    sink: DiagnosticSink | None,
    reason: Reason,
    owner: Worker | None = None,
    *,
    exit_code: int | None = None,
) -> None:
    """Offer one safe event without changing the caller's primary outcome."""
    operation, phase = _BOUNDARY[reason]
    fields: dict[str, object] = {
        "operation": operation,
        "phase": phase,
        "reason": reason.name,
    }
    if owner is not None:
        fields["attempt"] = owner.attempt.number
    valid_exit = type(exit_code) is int and 1 <= exit_code <= _MAX_EXIT_CODE
    if reason is Reason.BUILD_EXIT and valid_exit:
        fields["exit_code"] = exit_code
    if sink is not None:
        publish_diagnostic(None, Event("image", fields), sink)


def stage_refusal(sink: DiagnosticSink | None) -> cabc.Callable[[], None]:
    """Bind the stage supervisor to one closed reason.

    Returns
    -------
    cabc.Callable[[],None]
        A data-free callback for example for a failed handshake.
    """

    def refused() -> None:
        """Offer a fixed event without inspecting the exception."""
        report(sink, Reason.STAGE_REFUSED)

    return refused


def recovered(
    sink: DiagnosticSink | None, owner: Worker | None, state: State, *, pending: bool
) -> None:
    """Report only unresolved image evidence after committing the outcome."""
    if pending and state is State.INDETERMINATE:
        report(sink, Reason.UNRESOLVED, owner)
