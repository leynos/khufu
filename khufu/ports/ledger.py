"""Transactional record storage required by the ledger service."""

import typing as typ

if typ.TYPE_CHECKING:
    import contextlib

    from khufu.domain.image_receipts import ImageReceipt
    from khufu.domain.jobs import Change
    from khufu.domain.ledger import (
        Artefact,
        Digest,
        Event,
        Inventory,
        Job,
        Plan,
        Record,
        Step,
    )
    from khufu.domain.submission import Request


class ObjectReader(typ.Protocol):
    """Supply private bytes to the application for content verification."""

    def __call__(self, reference: Digest, /) -> bytes:
        """Read a single object by its declared identity.

        Returns
        -------
        bytes
            Unverified object contents.
        """
        ...


class Ledger(typ.Protocol):
    """Expose one transaction at a time per connection."""

    def transaction(self) -> contextlib.AbstractContextManager[None]:
        """Begin a write unit.

        Returns
        -------
        contextlib.AbstractContextManager[None]
            Commit on success and roll back on failure.
        """
        ...

    def find_submission(self, request: Request) -> tuple[Job, Plan] | None:
        """Resolve the scoped key, rejecting broken or cross-environment links.

        Returns
        -------
        tuple[Job, Plan] | None
            The existing submission and its plan, or no mapping.
        """
        ...

    def new_job_id(self) -> Digest:
        """Allocate an independent identity for a new job.

        Returns
        -------
        Digest
            The identity to pass to reserve_submission.
        """
        ...

    def reserve_submission(self, request: Request, identity: Digest) -> Job | None:
        """Insert a job and its key under the caller's writer lock.

        Returns
        -------
        Job | None
            New job, or None without writes if the plan is absent.
        """
        ...

    def insert(self, record: Record) -> None:
        """Append a record within a transaction."""
        ...

    def lookup[T: Record](self, kind: type[T], *identity: Digest) -> T | None:
        """Read a record by its primary identity.

        Returns
        -------
        T | None
            The requested row if present.
        """
        ...

    def owned[T: (Plan, Inventory)](
        self, kind: type[T], environment: Digest
    ) -> tuple[T, ...]:
        """Enumerate scoped references, for example store.owned(Plan, owner).

        Returns
        -------
        tuple[T, ...]
            Plans or resources in digest order.
        """
        ...

    def steps(self, job: Digest) -> tuple[Step, ...]:
        """Enumerate steps, for example store.steps(job_id).

        Returns
        -------
        tuple[Step, ...]
            All steps for this job in digest order.
        """
        ...

    def artefacts(self, event: Digest) -> tuple[Artefact, ...]:
        """Enumerate artefacts, for example store.artefacts(event_id).

        Returns
        -------
        tuple[Artefact, ...]
            All artefacts for this event in digest order.
        """
        ...

    def events(self, job: Digest) -> tuple[Event, ...]:
        """Read scoped events.

        Returns
        -------
        tuple[Event, ...]
            Related records in stable order.
        """
        ...

    def record(self, job: Digest, change: Change, event: Digest | None) -> None:
        """Append a change in the same transaction as the step event."""
        ...

    def history(self, job: Digest) -> tuple[Change, ...]:
        """Read typed changes in order.

        Returns
        -------
        tuple[Change,...]
            The immutable replay sequence.

        Raises
        ------
        LedgerError
            If the job is unknown or has unclassified legacy evidence.
        """
        ...

    def image_receipt(
        self, job: Digest, step: Digest, attempt: Digest
    ) -> ImageReceipt | None:
        """Recover one image declaration and its confirmed status.

        Returns
        -------
        ImageReceipt | None
            No receipt for unrelated or legacy attempts.
        """
        ...

    def save_image(self, job: Digest, step: Digest, receipt: ImageReceipt) -> None:
        """Record image provenance inside the corresponding writer transaction."""
        ...
