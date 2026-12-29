"""Reconcile job controls through the ledger and verified service boundary.

An independent observer may request cancellation without owning the worker.
A stopped process does not prove that its external effects were rolled back.
Retention is always an explicit request for one selected terminal identity.
"""

import enum
import typing as typ

from khufu.application import readiness
from khufu.application.job_controls import (
    SYSTEM_CLOCK,
    Clock,
    Observers,
    reconcile,
    settled,
)
from khufu.application.jobs import recover
from khufu.domain import supervision as svc
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import Phase, Run, State
from khufu.domain.ledger import Digest, Idempotency, Job, Plan
from khufu.domain.submission import Mode

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.ports.supervision import ControlStore, RetentionStore, WorkerStore


_TERMINAL = frozenset({State.SUCCEEDED, State.FAILED, State.CANCELLED, State.TIMED_OUT})


def unresolved(run: Run) -> bool:
    """Identify uncertain work, for example unresolved(recovered).

    Returns
    -------
    bool
        Whether a consumer observer still needs to classify an effect.
    """
    open_phases = {
        Phase.INTENT_RECORDED,
        Phase.NEEDS_RECONCILIATION,
        Phase.INDETERMINATE,
    }
    return any(item.phase in open_phases for item in run.attempts)


def _stopped(current: svc.Worker | None, owner: svc.Worker) -> bool:
    """Check that the finalizer belongs to the exact selected invocation.

    Returns
    -------
    bool
        True only after a matching worker has durably stopped.
    """
    if not current or not current.stop:
        return False
    return svc.valid_invocation(owner.invocation) and (
        current.attempt,
        current.invocation,
    ) == (owner.attempt, owner.invocation)


def _settle(
    store: ControlStore, owner: svc.Worker, prior: State, *, gone: bool
) -> State:
    """Recheck the attempt and finalizer after releasing the writer to stop.

    Returns
    -------
    State
        Durable state, including any result committed concurrently.
    """
    job = owner.attempt.job
    with store.transaction():
        run = recover(store, job)
        current = store.worker(job)
        if run.state is not prior:
            return run.state
        confirmed = current == owner and gone
        if not confirmed and not _stopped(current, owner):
            return run.state
        target = State.INTERRUPTED if unresolved(run) else State.CANCELLED
        store.record(job, target, None)
        return target


_FINALIZER_GRACE_SECONDS = 5.0


def _await_finalizer(store: ControlStore, owner: svc.Worker, clock: Clock) -> None:
    """Bound the grace period between leader exit and the ExecStopPost receipt."""
    deadline = clock.monotonic() + _FINALIZER_GRACE_SECONDS
    while store.worker(owner.attempt.job) == owner:
        if clock.monotonic() >= deadline:
            break
        clock.sleep(0.05)


def _cancel_unclaimed(store: ControlStore, job: Digest, state: State) -> State:
    """Close a queued job before dispatch while retaining legacy running jobs.

    Returns
    -------
    State
        The persisted outcome of the request.
    """
    if state is State.QUEUED:
        store.record(job, State.CANCELLED, None)
        return State.CANCELLED
    return state


class CancellationOptions(typ.TypedDict, total=False):
    """Provide optional worker inspection and a finalizer clock."""

    inspect: cabc.Callable[[svc.Attempt], svc.Observation | None] | None
    clock: Clock


def _managed(store: ControlStore, job: Digest) -> bool:
    """Authorize systemd observations only for explicitly supervised jobs.

    Returns
    -------
    bool
        False for legacy records even if a worker receipt survives.
    """
    return store.execution_mode(job) is Mode.SUPERVISED


def cancel(
    store: ControlStore,
    job: Digest,
    stop: cabc.Callable[[svc.Worker], bool],
    **options: typ.Unpack[CancellationOptions],
) -> State:
    """Request cancellation, for example cancel(store, job, service.stop).

    Returns
    -------
    State
        Current state. A pending stop remains non-terminal until verified.
    """
    with store.transaction():
        run = recover(store, job)
        if run.state not in {State.QUEUED, State.RUNNING}:
            return run.state
        if not _managed(store, job):
            return run.state
        owner = store.worker(job)
        store.request_cancel(job)
        if owner is None:
            return _cancel_unclaimed(store, job, run.state)
    can_stop = svc.valid_invocation(owner.invocation) and _retained(owner)
    if can_stop and stop(owner):
        _await_finalizer(store, owner, options.get("clock", SYSTEM_CLOCK))
    # A reserved start may still create its unit after an absent observation.
    gone = Observers(options.get("inspect")).gone(owner)
    return _settle(store, owner, run.state, gone=gone)


def _verify_resume(store: ControlStore, expected: Job) -> None:
    """Check both identities inside the resume transaction.

    Raises
    ------
    ValueError
        If the persisted job or its plan no longer matches the request.
    """
    if store.lookup(Job, expected.job) != expected:
        message = "stale job identity"
        raise ValueError(message)
    plan = Plan(expected.plan, expected.environment)
    if store.lookup(Plan, expected.plan, expected.environment) != plan:
        message = "stale plan identity"
        raise ValueError(message)


_NO_OBSERVERS = Observers()


def resume(
    store: ControlStore,
    expected: Job,
    *,
    key: Digest | None = None,
    observers: Observers = _NO_OBSERVERS,
) -> State:
    """Begin reconciliation, for example resume(store, frozen_job).

    Inspect before reserving the writer. Use the observation only if the
    persisted attempt still matches inside the transaction.

    Returns
    -------
    State
        The current state or a reconciliation barrier. No effect is replayed.
    """
    job = expected.job
    if not _managed(store, job):
        _verify_resume(store, expected)
        return recover(store, job).state
    owner = store.worker(job)
    gone = owner is None or observers.gone(owner)
    with store.transaction():
        _verify_resume(store, expected)
        if key is not None:
            _bind_resume(store, expected, key)
        run = recover(store, job)
        if run.state not in {State.INTERRUPTED, State.RECONCILING}:
            return run.state
        if not gone or store.worker(job) != owner:
            return run.state
        if run.state is State.INTERRUPTED:
            store.record(job, State.RECONCILING, None)
        store.clear_cancel(job)
    return reconcile(store, job, owner, observers)


def _retained(worker: svc.Worker | None) -> bool:
    """Keep worker history until a finalizer or a definitive denial arrives.

    Returns
    -------
    bool
        Whether a service may still own this job.
    """
    return worker is not None and not settled(worker)


class Inspection(enum.Enum):
    """Describe service ownership independently of a terminal worker result."""

    NOT_SUPERVISED = enum.auto()
    NO_ORPHAN = enum.auto()
    ORPHAN = enum.auto()
    UNKNOWN = enum.auto()


def inspect_ownership(
    store: ControlStore,
    job: Digest,
    inspect: cabc.Callable[[svc.Attempt], svc.Observation | None],
) -> Inspection:
    """Inspect one deterministic unit without adopting or signalling it.

    Returns
    -------
    Inspection
        A missing unit rules out an orphan only for a supervised job.
    """
    if not _managed(store, job):
        return Inspection.NOT_SUPERVISED
    owner = store.worker(job) or svc.Worker(svc.Attempt(job))
    seen = inspect(owner.attempt)
    if seen is None:
        return Inspection.UNKNOWN
    if owner.classify(seen) is svc.Verdict.ORPHAN:
        return Inspection.ORPHAN
    return Inspection.NO_ORPHAN


def prune(store: RetentionStore, job: Digest) -> bool:
    """Remove selected terminal detail, for example prune(store, done).

    Returns
    -------
    bool
        True only if this request discarded completed history.
    """
    with store.transaction():
        if not _managed(store, job) or store.control(job) == "pruned":
            return False
        run = recover(store, job)
        if run.state not in _TERMINAL or unresolved(run):
            return False
        if _retained(store.worker(job)):
            return False
        readiness.before_prune(store, job, run)
        store.discard(job)
        return True


def _bind_resume(store: ControlStore, expected: Job, key: Digest) -> None:
    """Bind the resume key to the original job inside the same transaction.

    Raises
    ------
    ValueError
        A different job already reserved this scoped key.
    """
    from khufu.domain.submission import Request

    plan = Plan(expected.plan, expected.environment)
    scope = Request(plan, ("jobs", "resume"), key).scope
    desired = Idempotency(expected.environment, scope, key, expected.job)
    prior = store.lookup(Idempotency, expected.environment, scope, key)
    if prior is None:
        store.insert(desired)
    elif prior != desired:
        message = "conflicting resume key"
        raise ValueError(message)


def fail_start(store: WorkerStore, current: svc.Worker, run: Run) -> None:
    """Commit a definite start failure through the legal queued transitions."""
    if run.state is not State.QUEUED:
        return
    for target in (State.INTERRUPTED, State.RECONCILING, State.FAILED):
        run = transition(run, target)
        store.record(current.attempt.job, target, None)


def interrupt(store: WorkerStore, current: svc.Worker, run: Run) -> None:
    """Preserve unresolved effects, for example interrupt(db, owner, run)."""
    job = current.attempt.job
    if current.denied and run.state is State.QUEUED:
        fail_start(store, current, run)
        return
    if run.state not in {State.QUEUED, State.RUNNING}:
        return
    requested = current.stop is not None and store.cancelling(job)
    target = State.CANCELLED if requested and not unresolved(run) else State.INTERRUPTED
    store.record(job, transition(run, target).state, None)
