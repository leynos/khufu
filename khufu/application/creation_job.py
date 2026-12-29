"""Bind a claimed creation command to the durable job state machine.

Only the supervised creation boundary may supply a child. Process status is
evidence of a reply, never proof that the resulting cluster belongs to us.
"""

import contextlib
import dataclasses as dc
import typing as typ

from khufu.application import job_controls, lifecycle, readiness, submission
from khufu.application import jobs as job_history
from khufu.application.diagnostics import Event
from khufu.application.publication import publish_diagnostic
from khufu.application.readiness import request as request
from khufu.domain import bootstrap, environment, identity_codec, jobs
from khufu.domain import ledger as m
from khufu.domain import submission as policy
from khufu.domain.environment import Creation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.supervision import Worker
    from khufu.ports import diagnostics, mutation_lock, supervision

    type _Stage = typ.Literal[
        "claim", "intent", "child", "reply", "pending", "observe", "readiness"
    ]


@dc.dataclass(frozen=True, slots=True)
class Candidate:
    """Host-admitted public inputs and the caller's hashed key."""

    creation: Creation
    key: m.Digest


@dc.dataclass(frozen=True, slots=True)
class Work(Candidate):
    """Frozen creation inputs and the invocation that already won the claim."""

    owner: Worker


def _new(
    store: supervision.CreationStore, expected: policy.Request, creation: Creation
) -> policy.Receipt:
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

    store: supervision.CreationStore
    candidate: policy.Request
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
            if readiness.registered(store, receipt.job) != (self.frozen, candidate.key):
                msg = "creation input mismatch"
                raise m.LedgerReferenceError(msg)
            return receipt


def submit(
    store: supervision.CreationStore,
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
        frozen = environment.candidate(creation.environment_id)
    except AttributeError, TypeError, ValueError:
        return policy.Refusal.LEDGER_INTEGRITY
    if frozen != creation:
        return policy.Refusal.LEDGER_INTEGRITY
    candidate = request(frozen, key)

    operation = _Reservation(store, candidate, frozen)
    return submission.admit(candidate, expected, observed, operation.reserve)


def reconstruct(store: supervision.CreationStore, owner: Worker) -> Work:
    """Restore a claimed request without granting permission to run it.

    Returns
    -------
    Work
        For example, execute rechecks this value inside the intent writer.

    Raises (from require_claim, registered and the ledger transaction)
    -----------------------------------------------------------------
    TransitionError
        For a stale, unverified or stopped worker, cancellation, pruning or a
        missing or non-running job.
    LedgerReferenceError
        For absent or inconsistent creation inputs, control, mode or mapping.
    LedgerError
        If the ledger cannot provide a writer snapshot or readable history.
    """
    with store.transaction():
        job = job_controls.require_claim(store, owner)
        creation, key = readiness.registered(store, job)
        return Work(creation, key, owner)


def _verify(store: supervision.CreationStore, work: Work, job: m.Job) -> None:
    """Reject stale claims or a different submission inside the writer transaction.

    Raises
    ------
    jobs.TransitionError
        If ownership, cancellation or the scoped mapping changed.
    """
    if job_controls.require_claim(store, work.owner) != job:
        raise jobs.TransitionError
    if readiness.registered(store, job) != (work.creation, work.key):
        raise jobs.TransitionError


def _require_available(store: supervision.CreationStore, job: m.Job) -> None:
    """Refuse adoption or duplicate creation before recording intent.

    Raises
    ------
    LedgerReferenceError
        For an environment with readiness or inventory evidence.
    jobs.TransitionError
        If another creation still has an unresolved effect.
    """
    facts = store.creation_facts(job)
    if facts.has_environment_readiness or facts.has_inventory:
        msg = "existing environment identity"
        raise m.LedgerReferenceError(msg)
    with contextlib.closing(store.creation_rivals(job)) as rivals:
        if any(
            lifecycle.unresolved(job_history.recover(store, rival)) for rival in rivals
        ):
            raise jobs.TransitionError


def _begin(store: supervision.CreationStore, work: Work, job: m.Job) -> None:
    """Reserve a single deployment effect for this job.

    Raises
    ------
    jobs.TransitionError
        For an earlier attempt or a stale worker.
    """
    intent = readiness.intent(job, work.key)
    with store.transaction():
        _verify(store, work, job)
        run = job_history.recover(store, job.job)
        _require_available(store, job)
        if run.attempts:
            raise jobs.TransitionError
        store.insert(m.Step(intent.step, job.job))
        job_history.record_change(store, job.job, run, intent)


def _finish(
    store: supervision.CreationStore, work: Work, job: m.Job, status: int
) -> None:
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


@dc.dataclass(slots=True)
class _Phase:
    """Track only a closed stage name while the worker holds its resources."""

    name: _Stage = "claim"


def _reason(error: Exception) -> str:
    """Classify without inspecting arguments or serializing the exception.

    Returns
    -------
    str
        For example, an unrecognized child error becomes failure.
    """
    match error:
        case jobs.TransitionError():
            return "transition"
        case bootstrap.TargetMismatchError():
            return "target"
        case m.LedgerError():
            return "ledger"
        case _:
            return "failure"


@contextlib.contextmanager
def _report(
    sink: diagnostics.DiagnosticSink | None, settled: str
) -> cabc.Generator[_Phase]:
    """Offer one event after the mutation lock and transaction have unwound.

    Yields
    ------
    _Phase
        The current stage, for example the observation before readiness.
    """
    phase = _Phase()
    outcome = "interrupted"
    try:
        yield phase
        outcome = settled
    except Exception as error:
        outcome = _reason(error)
        raise
    finally:
        if sink is not None:
            event = Event("creation", {"phase": phase.name, "outcome": outcome})
            publish_diagnostic(None, event, sink)


@dc.dataclass(frozen=True, slots=True)
class CreationWorker:
    """Share mutation services for one worker without persisting its sink."""

    store: supervision.CreationStore
    locks: mutation_lock.MutationLocks
    sink: diagnostics.DiagnosticSink | None = None

    async def execute(
        self,
        work: Work,
        child: cabc.Callable[[Creation], cabc.Awaitable[int]],
    ) -> None:
        """Record intent, invoke a bound command once and preserve uncertainty.

        For example, a zero child exit still requires authenticated reconciliation.
        Exceptions leave the intent for the supervised finalizer and resume path.
        """
        with (
            _report(self.sink, "indeterminate") as phase,
            job_controls.mutation(self.store, self.locks, work.owner, timeout=0) as job,
        ):
            phase.name = "intent"
            _begin(self.store, work, job)
            phase.name = "child"
            status = await child(work.creation)
            phase.name = "reply"
            _finish(self.store, work, job, status)

    async def complete(
        self,
        work: Work,
        source: supervision.CreationEvidence,
    ) -> bootstrap.Identity:
        """Commit a still-open intent after observing its target under lock.

        Returns
        -------
        bootstrap.Identity
            For example, a confirmed creation can now be read by job ID.
        """
        with (
            _report(self.sink, "succeeded") as phase,
            job_controls.mutation(self.store, self.locks, work.owner, timeout=0) as job,
        ):
            phase.name = "pending"
            with self.store.transaction():
                _pending(self.store, job, work)
            phase.name = "observe"
            observations = await source.observe(work.owner)
            identity = bootstrap.confirm_agreement(work.creation, *observations)
            phase.name = "readiness"
            with self.store.transaction():
                return _record(self.store, job, work, identity)


def _pending(
    store: supervision.CreationStore, job: m.Job, work: Work
) -> tuple[jobs.Run, jobs.Intent]:
    """Bind the same claim and intent on both sides of external observation.

    Returns
    -------
    tuple
        The authorized running job and exact open intent.

    Raises
    ------
    TransitionError
        If the intent or its event is missing or stale.
    """
    _verify(store, work, job)
    run = job_history.recover(store, job.job)
    effect = readiness.intent(job, work.key)
    if run.attempts != (jobs.Attempt(effect),):
        raise jobs.TransitionError
    if store.events(job.job) != (jobs.effect_event(job.job, effect),):
        raise jobs.TransitionError
    return run, effect


def _record(
    store: supervision.CreationStore, job: m.Job, work: Work, target: bootstrap.Identity
) -> bootstrap.Identity:
    """Publish only a complete result for this single open intent.

    Returns
    -------
    bootstrap.Identity
        The verified readback pending commit.
    """
    run, effect = _pending(store, job, work)
    digest = identity_codec.resource(target)
    store.insert(m.Inventory(digest, job.environment))
    store.save_readiness(job, target)
    observed = readiness.outcome(effect, digest)
    run = job_history.record_change(store, job.job, run, observed)
    job_history.record_change(store, job.job, run, jobs.State.SUCCEEDED)
    return readiness.verified(store, job.job)
