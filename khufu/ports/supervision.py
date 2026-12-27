"""Fixed service operations and transactional worker records."""

import typing as typ

from khufu.ports.ledger import Ledger

if typ.TYPE_CHECKING:
    from khufu.domain.ledger import Digest
    from khufu.domain.submission import Manager
    from khufu.domain.supervision import Attempt, Observation, Start, Worker


class Supervisor(typ.Protocol):
    """Expose no arbitrary commands or service control by string."""

    def probe(self, environment: Digest) -> Manager | None:
        """Return evidence for the reachable local user manager."""
        ...

    def start(self, attempt: Attempt) -> Start:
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


class ControlStore(WorkerStore, typ.Protocol):
    """Expose durable cancellation requests and retention under one writer."""

    def job_ids(
        self, *, after: Digest | None = None, environment: Digest | None = None
    ) -> tuple[Digest, ...]:
        """Read a stable page excluding pruned records."""
        ...

    def control(self, job: Digest) -> str | None:
        """Read a cancellation request, retention tombstone or absent marker."""
        ...

    def request_cancel(self, job: Digest) -> None:
        """Record a request without waiting for a worker."""
        ...

    def discard(self, job: Digest) -> None:
        """Remove eligible detail while retaining replay identities."""
        ...
