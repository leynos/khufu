"""Offer bounded image failure classifications outside ledger transactions.

Map image operations to closed event fields for the private diagnostic sink.
Keep client text and image identities out of reports so a failed observation
cannot expose input data or replace a durable receipt.
"""

import enum
import typing as typ

from khufu.application.diagnostics import Event
from khufu.application.publication import publish_diagnostic
from khufu.domain.images import (
    IdentityMismatchError,
    IdentityUnavailableError,
    PostBuildDriftError,
    StaleBuildError,
)
from khufu.domain.jobs import State
from khufu.ports.mutation_lock import LockBusyError

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.supervision import Worker
    from khufu.ports.diagnostics import DiagnosticSink as DiagnosticSink


class Reason(enum.Enum):
    """Fixed operation and phase pairs without any client-provided strings."""

    # Distinct causes may share the same operation and phase.
    LOCK_BUSY = enum.auto(), "build", "locking"
    PREFLIGHT_DRIFT = enum.auto(), "build", "preflight"
    COMMAND_DRIFT = enum.auto(), "build", "dispatching"
    BUILD_EXIT = enum.auto(), "build", "failed"
    IDENTITY_UNAVAILABLE = enum.auto(), "build", "inspection"
    IDENTITY_MISMATCH = enum.auto(), "build", "inspection"
    UNRESOLVED = enum.auto(), "recover", "indeterminate"
    STAGE_REFUSED = enum.auto(), "stage", "staging"
    EXPORT = enum.auto(), "archive", "export"
    LOAD = enum.auto(), "archive", "load"
    RELEASE = enum.auto(), "archive", "release"
    CLEANUP_UNRESOLVED = enum.auto(), "archive", "recovery"


# Match the most specific drift first because it also satisfies StaleBuildError.
_BUILD_REASONS: dict[type[Exception], Reason] = {
    LockBusyError: Reason.LOCK_BUSY,
    PostBuildDriftError: Reason.COMMAND_DRIFT,
    StaleBuildError: Reason.PREFLIGHT_DRIFT,
    IdentityMismatchError: Reason.IDENTITY_MISMATCH,
    IdentityUnavailableError: Reason.IDENTITY_UNAVAILABLE,
}
BUILD_ERRORS = tuple(_BUILD_REASONS)


def build_reason(error: Exception) -> Reason:
    """Classify a caught BUILD_ERRORS member without reading its text.

    Returns
    -------
    Reason
        The first matching category, for example LOCK_BUSY for a lock refusal.
    """
    return next(
        reason for kind, reason in _BUILD_REASONS.items() if isinstance(error, kind)
    )


_MAX_EXIT_CODE = 255


def report(
    sink: DiagnosticSink | None,
    reason: Reason,
    owner: Worker | None = None,
    *,
    exit_code: int | None = None,
) -> None:
    """Offer one safe event without changing the caller's primary outcome."""
    _, operation, phase = reason.value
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
