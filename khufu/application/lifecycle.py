"""Reconcile job controls through the ledger and verified service boundary.

An independent observer may request cancellation without owning the worker.
A stopped process does not prove that its external effects were rolled back.
Retention is always an explicit request for one selected terminal identity.
"""

import time
import typing as typ

from khufu.application.jobs import recover
from khufu.domain.jobs import Phase, Run, State
from khufu.domain.ledger import Digest, Idempotency, Job, Plan

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain.supervision import Worker
    from khufu.ports.supervision import ControlStore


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


def _settle(store: ControlStore, owner: Worker) -> State:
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
        if run.state is not State.RUNNING or not current:
            return run.state
        if current.attempt != owner.attempt or current.invocation != owner.invocation:
            return run.state
        if not current.stop:
            return run.state
        target = State.INTERRUPTED if unresolved(run) else State.CANCELLED
        store.record(job, target, None)
        return target


def cancel(
    store: ControlStore,
    job: Digest,
    stop: cabc.Callable[[Worker], bool],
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
        owner = store.worker(job)
        store.request_cancel(job)
        if owner is None:
            if run.state is State.QUEUED:
                store.record(job, State.CANCELLED, None)
                return State.CANCELLED
            return run.state
    if not owner.invocation or owner.denied:
        return run.state
    if not owner.stop and stop(owner):
        # The leader exits before ExecStopPost can persist the service result.
        deadline = time.monotonic() + 5
        while store.worker(job) == owner:
            if time.monotonic() >= deadline:
                break
            time.sleep(0.05)
    return _settle(store, owner)


def resume(store: ControlStore, expected: Job, *, key: Digest | None = None) -> State:
    """Begin reconciliation, for example resume(store, frozen_job).

    Returns
    -------
    State
        The current state or a reconciliation barrier. No effect is replayed.

    Raises
    ------
    ValueError
        If the requested job, environment or plan has changed.
    """
    job = expected.job
    with store.transaction():
        if store.lookup(Job, job) != expected:
            message = "stale job identity"
            raise ValueError(message)
        if store.lookup(Plan, expected.plan, expected.environment) != Plan(
            expected.plan, expected.environment
        ):
            message = "stale plan identity"
            raise ValueError(message)
        if key is not None:
            _bind_resume(store, expected, key)
        run = recover(store, job)
        if run.state is not State.INTERRUPTED:
            return run.state
        owner = store.worker(job)
        if owner is not None and not owner.stop:
            return run.state
        store.record(job, State.RECONCILING, None)
        return State.RECONCILING


def prune(store: ControlStore, job: Digest) -> bool:
    """Remove selected terminal detail, for example prune(store, done).

    Returns
    -------
    bool
        True only if this request discarded completed history.
    """
    with store.transaction():
        if store.control(job) == "pruned":
            return False
        run = recover(store, job)
        if run.state not in _TERMINAL or unresolved(run):
            return False
        worker = store.worker(job)
        if worker and not (worker.stop or worker.denied):
            return False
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
