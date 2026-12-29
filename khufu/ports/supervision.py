"""Fixed service operations and transactional worker records."""

import typing as typ

from khufu.ports.ledger import Ledger, LedgerReader

if typ.TYPE_CHECKING:
    import collections.abc as cabc
    import contextlib

    from khufu.domain import bootstrap, environment, ledger, submission, supervision


class Supervisor(typ.Protocol):
    """Expose no arbitrary commands or service control by string."""

    def probe(
        self, environment: ledger.Digest
    ) -> submission.Manager | submission.Session | None:
        """Return a reachable manager or verified session evidence for replay."""
        ...

    def start(
        self, attempt: supervision.Attempt
    ) -> supervision.Start | supervision.Accepted:
        """Request exactly one detached start."""
        ...

    def inspect(self, attempt: supervision.Attempt) -> supervision.Observation | None:
        """Read one bounded snapshot of the named service."""
        ...


class LocalRefusals(typ.Protocol):
    """Bind and recover refusal evidence for a start without an invocation."""

    def local_refusal(
        self, attempt: supervision.Attempt
    ) -> typ.Literal["LOCAL_ARGUMENT"] | None:
        """Read the retained pre-manager refusal, if present."""
        ...

    def reserve_local_refusal(self, attempt: supervision.Attempt) -> bool:
        """Bind a queued failure to an unchanged supervised reservation."""
        ...


class WorkerStore(Ledger, LocalRefusals, typ.Protocol):
    """Use the same writer reservation for job and service changes."""

    def cancelling(self, job: ledger.Digest) -> bool:
        """Read the current cancellation marker."""
        ...

    def worker(self, job: ledger.Digest) -> supervision.Worker | None:
        """Read the latest durable attempt."""
        ...

    def save_worker(self, worker: supervision.Worker) -> None:
        """Write an attempt inside a reserved writer transaction."""
        ...


class RefusalEvidence(typ.Protocol):
    """Read the retained attempt without granting mutation authority."""

    def target_refusal(self, job: ledger.Digest) -> supervision.Attempt | None:
        """Return the verified refusal attempt, if present."""
        ...


class JobObserver(LedgerReader, RefusalEvidence, typ.Protocol):
    """Read an indexed window or verify a worker lock timeout."""

    def observation(self) -> contextlib.AbstractContextManager[None]:
        """Pin history and worker evidence for exactly one read-only poll."""
        ...

    def job_page(
        self, after: bytes, environment: bytes | None, limit: int
    ) -> tuple[str, tuple[ledger.Digest, ...]]:
        """Read an indexed window and its revision from the same snapshot."""
        ...

    def lock_conflict(self, job: ledger.Digest) -> bool:
        """Read only the most recent verified worker outcome."""
        ...


class JobIndex(typ.Protocol):
    """Expose the same visible job identities to controls and observers."""

    def control(self, job: ledger.Digest) -> str | None:
        """Read a cancellation request, retention tombstone or absent marker."""
        ...

    def selected(self, reference: bytes) -> ledger.Digest | None:
        """Resolve one complete identifier, excluding retention tombstones."""
        ...

    def job_ids(
        self,
        *,
        after: ledger.Digest | None = None,
        environment: ledger.Digest | None = None,
    ) -> tuple[ledger.Digest, ...]:
        """Read a stable page excluding pruned records."""
        ...


class CreationFacts(typ.NamedTuple):
    """Independent witnesses for admission and retention inside one writer."""

    has_environment_readiness: bool
    has_inventory: bool
    has_readiness: bool
    has_request: bool
    has_create_scope: bool


class RefusalStore(RefusalEvidence, typ.Protocol):
    """Validate control ownership and retain target refusals."""

    def has_open_control(self, job: ledger.Job) -> bool:
        """Check for a present empty slot in the exact environment."""
        ...

    def save_target_refusal(self, owner: supervision.Worker) -> None:
        """Bind one target refusal to its claimed worker."""
        ...


class ControlStore(WorkerStore, JobIndex, RefusalStore, typ.Protocol):
    """Expose durable cancellation requests and retention under one writer."""

    def request_cancel(self, job: ledger.Digest) -> None:
        """Record a request without waiting for a worker."""
        ...

    def clear_cancel(self, job: ledger.Digest) -> None:
        """Remove only a pending cancellation under the recovery reservation."""
        ...

    def discard(self, job: ledger.Digest) -> None:
        """Remove eligible detail while retaining replay identities."""
        ...


class CreationReader(typ.Protocol):
    """Expose typed creation evidence without granting mutation authority."""

    def creation_request(
        self, job: ledger.Job
    ) -> tuple[environment.Creation, ledger.Digest]:
        """Restore a bounded request and its original key."""
        ...

    def readiness_record(
        self, job: ledger.Job
    ) -> tuple[ledger.Digest, bootstrap.Identity]:
        """Read a bounded identity with matching inventory."""
        ...

    def creation_facts(self, job: ledger.Job) -> CreationFacts:
        """Read independent environment and job facts without inferring success."""
        ...


class RetentionStore(ControlStore, CreationReader, typ.Protocol):
    """Check all independent creation witnesses before pruning job history."""


class CreationStore(RetentionStore, typ.Protocol):
    """Retain the public request and guard a single creation effect."""

    def save_creation(
        self, job: ledger.Job, key: ledger.Digest, creation: environment.Creation
    ) -> None:
        """Record one admitted request inside its reservation."""
        ...

    def creation_rivals(self, job: ledger.Job) -> cabc.Generator[ledger.Digest]:
        """Stream competing creation jobs until exhausted or closed."""
        ...

    def save_readiness(self, job: ledger.Job, target: bootstrap.Identity) -> None:
        """Bind the inventory digest to the immutable identity."""
        ...


class CreationEvidence(typ.Protocol):
    """Authenticated external observations collected under the mutation lock."""

    async def observe(
        self, owner: supervision.Worker
    ) -> tuple[bootstrap.Origin, bootstrap.Observation, bootstrap.Observation]:
        """Verify invocation evidence and independently inspect the target twice."""
        ...
