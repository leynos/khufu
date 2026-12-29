"""Private observations shared by dispatch, worker entry and recovery."""

import enum
import typing as typ

from khufu.application.diagnostics import Event
from khufu.application.publication import publish_diagnostic

if typ.TYPE_CHECKING:
    from khufu.domain.supervision import Attempt
    from khufu.ports.diagnostics import DiagnosticSink


class Reason(enum.Enum):
    """Only these operation, state and reason combinations reach the sink."""

    LOCAL_ARGUMENT = "start", "invalid", enum.auto()
    ACCESS_DENIED = "start", "denied", enum.auto()
    NO_REPLY = "start", "uncertain", enum.auto()
    MANAGER_EXIT = "start", "uncertain", enum.auto()
    INVALID_RECEIPT = "start", "uncertain", enum.auto()
    CGROUP_MISMATCH = "worker", "refused", enum.auto()
    RECEIPT_DEADLINE = "worker", "refused", enum.auto()
    CLAIM_REFUSED = "worker", "refused", enum.auto()
    INVALID_IDENTITY = "worker", "refused", enum.auto()
    FINALIZER_STALE = "finalize", "rejected", enum.auto()
    FINALIZER_REJECTED = "finalize", "rejected", enum.auto()
    IDENTITY_MISMATCH = "finalize", "rejected", enum.auto()
    ORPHAN = "inspect", "orphan", enum.auto()
    UNKNOWN = "inspect", "unknown", enum.auto()
    STALE_INSPECTION = "inspect", "unknown", enum.auto()


def report(sink: DiagnosticSink | None, attempt: Attempt, reason: Reason) -> None:
    """Offer bounded metadata after leaving the writer, ignoring enqueue status."""
    if sink is None:
        return
    operation, state, _ = reason.value
    fields: dict[str, object] = {
        "operation": operation,
        "attempt": attempt.number,
        "state": state,
        "reason": reason.name,
    }
    publish_diagnostic(None, Event("supervision", fields), sink)
