"""Fixed service operations and transactional worker records."""

import typing as typ

from khufu.ports.ledger import Ledger, LedgerReader

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.domain.submission import Manager, Session
    from khufu.domain.supervision import Accepted, Attempt, Observation, Start, Worker


class Supervisor(typ.Protocol):
    """Expose no arbitrary commands or service control by string."""

    def probe(self, environment: Digest) -> Manager | Session | None:
        """Return a reachable manager or verified session evidence for replay."""
        ...

    def start(self, attempt: Attempt) -> Start | Accepted:
        """Request exactly one detached start."""
        ...

    def inspect(self, attempt: Attempt) -> Observation | None:
        """Read one bounded snapshot of the named service."""
        ...


class WorkerStore(Ledger, typ.Protocol):
    """Use the same writer reservation for job and service changes."""

    def cancelling(self, job: Digest) -> bool:
        """Read the current cancellation marker."""
        ...

    def worker(self, job: Digest) -> Worker | None:
        """Read the latest durable attempt."""
        ...

    def save_worker(self, worker: Worker) -> None:
        """Write an attempt inside a reserved writer transaction."""
        ...


class JobObserver(LedgerReader, typ.Protocol):
    """Read an indexed window or verify a worker lock timeout."""

    def job_page(
        self, after: bytes, environment: bytes | None, limit: int
    ) -> tuple[str, tuple[Digest, ...]]:
        """Read an indexed window and its revision from the same snapshot."""
        ...

    def lock_conflict(self, job: Digest) -> bool:
        """Read only the most recent verified worker outcome."""
        ...


class JobIndex(typ.Protocol):
    """Expose the same visible job identities to controls and observers."""

    def control(self, job: Digest) -> str | None:
        """Read a cancellation request, retention tombstone or absent marker."""
        ...

    def selected(self, reference: bytes) -> Digest | None:
        """Resolve one complete identifier, excluding retention tombstones."""
        ...

    def job_ids(
        self, *, after: Digest | None = None, environment: Digest | None = None
    ) -> tuple[Digest, ...]:
        """Read a stable page excluding pruned records."""
        ...


class ControlStore(WorkerStore, JobIndex, typ.Protocol):
    """Expose durable cancellation requests and retention under one writer."""

    def request_cancel(self, job: Digest) -> None:
        """Record a request without waiting for a worker."""
        ...

    def clear_cancel(self, job: Digest) -> None:
        """Remove only a pending cancellation under the recovery reservation."""
        ...

    def discard(self, job: Digest) -> None:
        """Remove eligible detail while retaining replay identities."""
        ...
