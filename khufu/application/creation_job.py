"""Bind a claimed creation command to the durable job state machine.

Only the supervised creation boundary may supply a child. Process status is
evidence of a reply, never proof that the resulting cluster belongs to us.
"""

import dataclasses as dc
import typing as typ

from khufu.application import job_controls, lifecycle, submission
from khufu.application import jobs as job_history
from khufu.domain import environment, jobs
from khufu.domain import ledger as m
from khufu.domain import submission as policy
from khufu.domain.environment import Creation
from khufu.domain.submission import Request

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.supervision import Worker
    from khufu.ports.mutation_lock import MutationLocks
    from khufu.ports.supervision import CreationStore


@dc.dataclass(frozen=True, slots=True)
class Candidate:
    """Host-admitted public inputs and the caller's hashed key."""

    creation: Creation
    key: m.Digest


@dc.dataclass(frozen=True, slots=True)
class Work(Candidate):
    """Frozen creation inputs and the invocation that already won the claim."""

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


def _registered(store: CreationStore, job: m.Job) -> tuple[Creation, m.Digest]:
    """Cross-check the request against the job's original forward mapping.

    Returns
    -------
    tuple[Creation, m.Digest]
        Inputs for replay or further claim checks.

    Raises
    ------
    LedgerReferenceError
        If either the scoped mapping or mode is missing or stale.
    """
    creation, key = store.creation_request(job)
    expected = request(creation, key)
    if store.execution_mode(
        job.job
    ) is not policy.Mode.SUPERVISED or store.find_submission(expected) != (
        job,
        expected.plan,
    ):
        msg = "unbound creation job"
        raise m.LedgerReferenceError(msg)
    return creation, key


def _new(store: CreationStore, expected: Request, creation: Creation) -> policy.Receipt:
    """Save every reference before returning a fresh job.

    Returns
    -------
    policy.Receipt
        Internal reservation pending commit.

    Raises
    ------
    LedgerReferenceError
        For a late refusal that must roll back earlier writes.
    """
    plan = expected.plan
    if store.lookup(m.Environment, plan.environment) is None:
        store.insert(m.Environment(plan.environment))
    if store.lookup(m.Plan, plan.plan, plan.environment) is None:
        store.insert(plan)
    job = store.reserve_submission(expected, store.new_job_id(), policy.Mode.SUPERVISED)
    if job is None:
        msg = "unavailable creation plan"
        raise m.LedgerReferenceError(msg)
    store.save_creation(job, expected.key, creation)
    return policy.Receipt(job, created=True)


@dc.dataclass(frozen=True, slots=True)
class _Reservation:
    """One immutable candidate shared across both reservation attempts."""

    store: CreationStore
    candidate: Request
    frozen: Creation

    def reserve(
        self, mode: policy.Mode, *, reread: bool
    ) -> policy.Receipt | policy.Refusal:
        """Verify both new and replayed records before committing.

        Returns
        -------
        policy.Receipt | policy.Refusal
            One verified reservation or an early refusal.

        Raises
        ------
        LedgerReferenceError
            On conflicting stored inputs.
        """
        store, candidate = self.store, self.candidate
        with store.transaction():
            prior = submission.prior(store, candidate, mode, reread=reread)
            if isinstance(prior, policy.Refusal):
                return prior
            receipt = prior or _new(store, candidate, self.frozen)
            if _registered(store, receipt.job) != (self.frozen, candidate.key):
                msg = "creation input mismatch"
                raise m.LedgerReferenceError(msg)
            return receipt


def submit(
    store: CreationStore,
    inputs: Candidate,
    expected: policy.Manager,
    observed: policy.Manager | policy.Session | None,
) -> policy.Receipt | policy.Refusal:
    """Reserve public inputs after environment.admit and manager inspection.

    Returns
    -------
    policy.Receipt | policy.Refusal
        For example, an identical replay returns the original job unchanged.
    """
    creation, key = inputs.creation, inputs.key
    if type(creation) is not Creation or type(key) is not m.Digest:
        return policy.Refusal.LEDGER_INTEGRITY
    try:
        frozen = environment.restore(
            creation.environment_id.encode("ascii"), creation.encoding
        )
    except AttributeError, TypeError, ValueError:
        return policy.Refusal.LEDGER_INTEGRITY
    if frozen != creation:
        return policy.Refusal.LEDGER_INTEGRITY
    candidate = request(frozen, key)

    operation = _Reservation(store, candidate, frozen)
    return submission.admit(candidate, expected, observed, operation.reserve)


def reconstruct(store: CreationStore, owner: Worker) -> Work:
    """Restore a claimed request without granting permission to run it.

    Returns
    -------
    Work
        For example, execute rechecks this value inside the intent writer.
    """
    with store.transaction():
        job = job_controls.require_claim(store, owner)
        creation, key = _registered(store, job)
        return Work(creation, key, owner)


def _verify(store: CreationStore, work: Work, job: m.Job) -> None:
    """Reject stale claims or a different submission inside the writer transaction.

    Raises
    ------
    jobs.TransitionError
        If ownership, cancellation or the scoped mapping changed.
    """
    if job_controls.require_claim(store, work.owner) != job:
        raise jobs.TransitionError
    if _registered(store, job) != (work.creation, work.key):
        raise jobs.TransitionError


def _begin(store: CreationStore, work: Work, job: m.Job) -> None:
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
        if any(
            lifecycle.unresolved(job_history.recover(store, rival))
            for rival in store.creation_rivals(job)
        ):
            raise jobs.TransitionError
        if run.attempts:
            raise jobs.TransitionError
        store.insert(m.Step(step, job.job))
        job_history.record_change(store, job.job, run, intent)


def _finish(store: CreationStore, work: Work, job: m.Job, status: int) -> None:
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
    store: CreationStore,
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
