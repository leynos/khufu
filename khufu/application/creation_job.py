"""Bind a claimed creation command to the durable job state machine.

Only the supervised creation boundary may supply a child. Process status is
evidence of a reply, never proof that the resulting cluster belongs to us.
"""

import dataclasses as dc
import typing as typ

from khufu.application import job_controls
from khufu.application import jobs as job_history
from khufu.domain import jobs
from khufu.domain import ledger as m
from khufu.domain.submission import Request

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.environment import Creation
    from khufu.domain.supervision import Worker
    from khufu.ports.mutation_lock import MutationLocks
    from khufu.ports.supervision import ControlStore


@dc.dataclass(frozen=True, slots=True)
class Work:
    """Frozen creation inputs and the invocation that already won the claim."""

    creation: Creation
    key: m.Digest
    owner: Worker


def request(creation: Creation, key: m.Digest) -> Request:
    """Bind the environment separately from its platform and configuration.

    Returns
    -------
    Request
        For example, submit the result with matching expected and observed managers.
    """
    environment = m.Digest.of(creation.environment_id.encode("ascii"))
    plan = m.Plan(m.Digest.of(creation.encoding), environment)
    return Request(plan, ("environment", "create"), key)


def _verify(store: ControlStore, work: Work, job: m.Job) -> None:
    """Reject stale claims or a different submission inside the writer transaction.

    Raises
    ------
    jobs.TransitionError
        If ownership, cancellation or the scoped mapping changed.
    """
    expected = request(work.creation, work.key)
    if store.worker(job.job) != work.owner or store.cancelling(job.job):
        raise jobs.TransitionError
    if store.find_submission(expected) != (job, expected.plan):
        raise jobs.TransitionError


def _begin(store: ControlStore, work: Work, job: m.Job) -> None:
    """Reserve a single deployment effect for this job.

    Raises
    ------
    jobs.TransitionError
        For an earlier attempt or a stale worker.
    """
    step = m.Digest.of(b"environment.create" + job.job.value)
    intent = jobs.Intent(
        step,
        m.Digest.of(step.value + work.key.value),
        jobs.Effect.DEPLOY,
        job.plan,
        m.Digest.of(b"environment.create.kind.exit.v1"),
        jobs.Retry.NEVER,
        jobs.Recovery.NO_REPLAY,
    )
    with store.transaction():
        _verify(store, work, job)
        run = job_history.recover(store, job.job)
        if run.attempts:
            raise jobs.TransitionError
        store.insert(m.Step(step, job.job))
        job_history.record_change(store, job.job, run, intent)


def _finish(store: ControlStore, work: Work, job: m.Job, status: int) -> None:
    """Commit a redacted command reply without asserting target identity.

    Raises
    ------
    jobs.TransitionError
        If a malformed reply, worker loss or cancellation prevents recording.
    """
    if type(status) is not int:
        raise jobs.TransitionError
    with store.transaction():
        _verify(store, work, job)
        run = job_history.recover(store, job.job)
        (pending,) = run.attempts
        observation = jobs.Observation(
            pending.intent.step,
            pending.intent.attempt,
            jobs.Result.AMBIGUOUS,
            m.Digest.of(f"kind.exit:{status}".encode("ascii")),
        )
        for change in (jobs.State.INTERRUPTED, jobs.State.RECONCILING, observation):
            run = job_history.record_change(store, job.job, run, change)


async def execute(
    store: ControlStore,
    locks: MutationLocks,
    work: Work,
    child: cabc.Callable[[Creation], cabc.Awaitable[int]],
) -> None:
    """Record intent, invoke a bound command once and preserve uncertainty.

    For example, a zero child exit still requires authenticated reconciliation.
    Exceptions leave the intent for the supervised finalizer and resume path.
    """
    with job_controls.mutation(store, locks, work.owner, timeout=0) as job:
        _begin(store, work, job)
        status = await child(work.creation)
        _finish(store, work, job, status)
