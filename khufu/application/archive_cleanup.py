"""Record private archive cleanup through the existing supervised job history.

A cleanup intent owns an attempt-scoped reservation. Its inputs identify the
directory and worker, and its observer identifies the unpublished file. A
failed cleanup retains the intent and separate evidence for a bounded retry.
"""

import contextlib
import dataclasses as dc
import typing as typ

from khufu.application import image_diagnostics, job_controls
from khufu.application.image_diagnostics import Reason
from khufu.application.jobs import record_change, recover
from khufu.domain import jobs
from khufu.domain.image_export import TransferFailure
from khufu.domain.ledger import Artefact, Digest, Job, Step

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.application.images import ImageWorker
    from khufu.domain.image_receipts import ImageReceipt
    from khufu.domain.supervision import Worker
    from khufu.ports.archive import Transfer
    from khufu.ports.supervision import ControlStore


@dc.dataclass(frozen=True, slots=True)
class ArchiveJournal:
    """Bind the cleanup history to one verified worker and its build step."""

    store: ControlStore
    owner: Worker
    build_step: Digest
    build: ImageReceipt

    @property
    def job(self) -> Digest:
        """Identify the job from the worker claim.

        Returns
        -------
        Digest
            For example, the same job for worker attempts one and two.
        """
        return self.owner.attempt.job

    @property
    def step(self) -> Digest:
        """Use a separate step for the single-use archive.

        Returns
        -------
        Digest
            For example, repeated cleanup resolves to the same step.
        """
        return Digest.of(b"archive-v1" + self.job.value + self.build.attempt.value)

    def verify(self) -> jobs.Run:
        """Recheck the attempt and its exact successful build inside a transaction.

        Returns
        -------
        jobs.Run
            The current history for this owner.

        Raises
        ------
        jobs.TransitionError
            For example, a newer service attempt has superseded this worker.
        """
        worker = self.store.worker(self.job)
        if worker is None or not job_controls.is_supervised(self.store, self.job):
            raise jobs.TransitionError
        if any((
            not self.owner.invocation,
            worker.attempt != self.owner.attempt,
            worker.invocation != self.owner.invocation,
            self.store.image_receipt(self.job, self.build_step, self.build.attempt)
            != self.build,
        )):
            raise jobs.TransitionError
        return recover(self.store, self.job)

    def reserve(self, scope: Digest, marker: Digest) -> jobs.Intent:
        """Commit ownership before publishing a name, for example before linkat.

        Returns
        -------
        jobs.Intent
            The exact declaration to resolve on cleanup.
        """
        intent = jobs.Intent(
            self.step,
            jobs.archive_attempt(self.step),
            jobs.Effect.CLEANUP,
            scope,
            marker,
            jobs.Retry.NEVER,
            jobs.Recovery.OBSERVE,
        )
        with self.store.transaction():
            run = self.verify()
            self.store.insert(Step(self.step, self.job))
            record_change(self.store, self.job, run, intent)
        return intent

    def evidence(self, intent: jobs.Intent, value: Digest) -> None:
        """Attach evidence such as an archive digest without closing cleanup."""
        event = jobs.effect_event(self.job, intent).event
        item = Artefact(Digest.of(event.value + value.value), event)
        with self.store.transaction():
            self.verify()
            if item not in self.store.artefacts(event):
                self.store.insert(item)

    def complete(self, intent: jobs.Intent) -> None:
        """Confirm cleanup independently of any primary export failure."""
        outcome = jobs.Observation(
            self.step,
            intent.attempt,
            jobs.Result.SUCCESS,
            Digest.of(b"archive-absent" + intent.inputs.value),
        )
        with self.store.transaction():
            run = self.verify()
            record_change(self.store, self.job, run, outcome)


def _journal(
    store: ControlStore, worker: ImageWorker, step: Digest, archive: Transfer
) -> ArchiveJournal:
    """Bind the supervised reservation to the claimant.

    Returns
    -------
    ArchiveJournal
        A journal for one build and job.

    Raises
    ------
    jobs.TransitionError
        For example, the worker belongs to a different job.
    """
    if archive.job != worker.owner.attempt.job:
        raise jobs.TransitionError
    return ArchiveJournal(store, worker.owner, step, archive.build)


_REASONS = {
    TransferFailure.EXPORT: Reason.EXPORT,
    TransferFailure.LOAD: Reason.LOAD,
    TransferFailure.RELEASE: Reason.RELEASE,
}


@contextlib.contextmanager
def managed(
    store: ControlStore, worker: ImageWorker, step: Digest, archive: Transfer
) -> cabc.Generator[None]:
    """Run export and load under the verified worker lock.

    Yields
    ------
    None
        For example, the caller can export once inside this scope.
    """
    journal = _journal(store, worker, step, archive)
    status = None
    try:
        with (
            job_controls.mutation(
                store, worker.locks, worker.owner, timeout=worker.timeout
            ),
            archive.publish(journal, worker.owner.invocation or "") as status,
        ):
            yield
    finally:
        if status and (failure := status.first):
            image_diagnostics.report(worker.sink, _REASONS[failure], worker.owner)


@dc.dataclass(frozen=True, slots=True)
class LostWorker:
    """Combine the original worker claim with the manager inspection boundary."""

    worker: ImageWorker
    checks: job_controls.Observers


def recover_cleanup(
    store: ControlStore,
    lost: LostWorker,
    step: Digest,
    archive: Transfer,
) -> bool:
    """Resolve a verified lost worker's cleanup without exporting again.

    Returns
    -------
    bool
        True for committed removal, including a repeated recovery.
    """
    worker = lost.worker
    journal = _journal(store, worker, step, archive)
    job = store.lookup(Job, archive.job)
    owner = store.worker(archive.job)
    if job is None or owner is None:
        return False
    if not job_controls.is_supervised(store, archive.job):
        return False
    if not lost.checks.gone(owner):
        return False
    if not job_controls.is_supervised(store, archive.job):
        return False
    with worker.locks.hold(job.environment, worker.timeout):
        resolved = _locked_recovery(journal, archive, owner)
    if resolved is Reason.CLEANUP_UNRESOLVED:
        image_diagnostics.report(lost.checks.sink, Reason.CLEANUP_UNRESOLVED, owner)
    return resolved is True


def _begin_recovery(
    journal: ArchiveJournal, archive: Transfer, owner: Worker
) -> tuple[jobs.Run, jobs.Attempt] | None:
    """Recheck ownership and resume the exact interrupted attempt atomically.

    Returns
    -------
    tuple[jobs.Run, jobs.Attempt] | None
        The current history and attempt, or None for an ineligible replay.
    """
    store = journal.store
    with store.transaction():
        if not job_controls.is_supervised(store, archive.job):
            return None
        run = journal.verify()
        if store.worker(archive.job) != owner:
            return None
        attempt = run.latest(journal.step)
        if attempt is None:
            return None
        if run.state is jobs.State.INTERRUPTED:
            run = record_change(store, archive.job, run, jobs.State.RECONCILING)
    return run, attempt


def _locked_recovery(
    journal: ArchiveJournal, archive: Transfer, owner: Worker
) -> bool | Reason:
    """Resolve the same intent while holding the environment mutation lock.

    Returns
    -------
    bool | Reason
        A reason only when a verified pending attempt failed to settle.
    """
    current = _begin_recovery(journal, archive, owner)
    if current is None:
        return False
    run, attempt = current
    if attempt.outcome:
        return attempt.outcome.result is jobs.Result.SUCCESS
    if run.state not in {jobs.State.RUNNING, jobs.State.RECONCILING}:
        return False
    return (
        archive.resolve(journal, owner.invocation or "", attempt.intent)
        or Reason.CLEANUP_UNRESOLVED
    )
