"""One detached dispatch per committed receipt, with read-only recovery."""

import dataclasses as dc
import re
import typing as typ

from khufu.application.jobs import recover
from khufu.application.lifecycle import unresolved
from khufu.application.submission import submit
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import State
from khufu.domain.submission import Manager, Mode, Refusal, Session, Status
from khufu.domain.supervision import Accepted, Attempt, Start, Verdict, Worker

if typ.TYPE_CHECKING:
    from khufu.domain.submission import Request
    from khufu.domain.supervision import Observation, Stop
    from khufu.ports.supervision import Supervisor, WorkerStore


def _active_invocation(seen: Observation | None, identity: str) -> bool:
    """Authenticate an active service before entering a writer transaction.

    Returns
    -------
    bool
        True only for a matching, healthy manager invocation.
    """
    if not seen or (seen.active, seen.result) != ("active", "success"):
        return False
    return seen.matches(identity)


def claim(
    store: WorkerStore, attempt: Attempt, identity: str, seen: Observation | None
) -> bool:
    """Bind the worker once before effects, for example claim(db, task, uid, seen).

    Returns
    -------
    bool
        True only for the process winning this invocation.
    """
    if not _active_invocation(seen, identity):
        return False
    with store.transaction():
        if store.worker(attempt.job) != Worker(attempt, identity):
            return False
        run = recover(store, attempt.job)
        if run.state is not State.QUEUED:
            return False
        state = State.CANCELLED if store.cancelling(attempt.job) else State.RUNNING
        store.record(attempt.job, transition(run, state).state, None)
        store.save_worker(Worker(attempt, identity))
    return state is State.RUNNING


def _owns_stop(current: Worker, attempt: Attempt, identity: str) -> bool:
    """Match the stopping process to the attempt before recording its result.

    Returns
    -------
    bool
        Whether a nonempty invocation identifies this exact attempt.
    """
    return bool(identity) and (current.attempt, current.invocation) == (
        attempt,
        identity,
    )


def finalize(store: WorkerStore, attempt: Attempt, identity: str, stop: Stop) -> bool:
    """Record the first verified event, for example finalize(db, task, uid, stop).

    Returns
    -------
    bool
        True for the original event and exact replays only.
    """
    if not re.fullmatch(r"[a-f0-9]{32}", stop.event or ""):
        return False
    with store.transaction():
        current = store.worker(attempt.job)
        if current is None or not _owns_stop(current, attempt, identity):
            return False
        if current.stop is not None:
            return current.stop == stop
        finished = dc.replace(current, stop=stop)
        store.save_worker(finished)
        _interrupt(store, finished)
    return True


def _deny(store: WorkerStore, attempt: Attempt) -> None:
    """Commit a definite failure through the legal state path in one transaction."""
    with store.transaction():
        run = recover(store, attempt.job)
        if (
            store.worker(attempt.job) != Worker(attempt)
            or run.state is not State.QUEUED
        ):
            return
        for target in (State.INTERRUPTED, State.RECONCILING, State.FAILED):
            run = transition(run, target)
            store.record(attempt.job, target, None)
        store.save_worker(Worker(attempt, denied=True))


def _reserve_worker(store: WorkerStore, attempt: Attempt) -> bool:
    """Close the cancellation race between submission and manager dispatch.

    Returns
    -------
    bool
        True if the job is still queued and the worker was reserved.
    """
    with store.transaction():
        if recover(store, attempt.job).state is not State.QUEUED:
            return False
        store.save_worker(Worker(attempt))
    return True


def _accept(store: WorkerStore, attempt: Attempt, reply: Accepted) -> None:
    """Bind the manager receipt only if no concurrent worker has claimed it."""
    with store.transaction():
        if store.worker(attempt.job) == Worker(attempt):
            store.save_worker(Worker(attempt, reply.invocation))


def _start_new(
    store: WorkerStore, host: Supervisor, attempt: Attempt
) -> Start | Accepted | None:
    """Reserve and launch only a fresh supervised attempt.

    Returns
    -------
    Start | Accepted | None
        No launch when another transaction has already changed the job.
    """
    if not _reserve_worker(store, attempt):
        return None
    reply = host.start(attempt)
    if isinstance(reply, Accepted):
        _accept(store, attempt, reply)
    return reply


def _can_observe(observed: Manager | Session | None, mode: Mode | None) -> bool:
    """Require a reachable manager and persisted supervision before inspection.

    Returns
    -------
    bool
        False for a confirmed-absence replay or an unresolved owner.
    """
    reachable = isinstance(observed, Manager) or (
        isinstance(observed, Session) and observed.status is Status.REACHABLE
    )
    return reachable and mode is Mode.SUPERVISED


def supervise(
    store: WorkerStore, host: Supervisor, request: Request, expected: Manager
) -> Verdict | Refusal:
    """Dispatch only fresh receipts, for example supervise(db, host, req, owner).

    Returns
    -------
    Verdict | Refusal
        Classified observation or pre-dispatch failure.
    """
    observed = host.probe(request.plan.environment)
    receipt = submit(store, request, expected, observed)
    if isinstance(receipt, Refusal):
        return receipt
    job = receipt.job.job
    if not _can_observe(observed, store.execution_mode(job)):
        return Verdict.UNKNOWN
    attempt = Attempt(job)
    reply = _start_new(store, host, attempt) if receipt.created else Start.UNCERTAIN
    if reply is None:
        return Verdict.UNKNOWN
    seen = host.inspect(attempt)
    if reply is Start.DENIED and getattr(seen, "load", None) == "not-found":
        _deny(store, attempt)
    current = store.worker(job)
    if not current:
        return Verdict.UNKNOWN
    return _reconcile(store, current, seen)


def _interrupt(store: WorkerStore, current: Worker) -> None:
    """Preserve unresolved effects on worker loss, for example _interrupt(db, owner)."""
    job = current.attempt.job
    run = recover(store, job)
    if run.state in {State.QUEUED, State.RUNNING}:
        target = State.INTERRUPTED
        requested = current.stop is not None and store.cancelling(job)
        if requested and not unresolved(run):
            target = State.CANCELLED
        store.record(job, transition(run, target).state, None)


def _service_gone(current: Worker, seen: Observation) -> bool:
    """Classify a manager observation against the recorded invocation.

    Returns
    -------
    bool
        Whether a finalizer, collection or matching inactive service proves loss.
    """
    inactive = seen.matches(current.invocation) and seen.active in {
        "inactive",
        "failed",
    }
    return any((seen.load == "not-found", inactive, current.stop))


def _interrupt_current(store: WorkerStore, current: Worker) -> None:
    """Discard a stale observation when another process advanced the attempt."""
    with store.transaction():
        if store.worker(current.attempt.job) == current:
            _interrupt(store, current)


def _reconcile(
    store: WorkerStore, current: Worker, seen: Observation | None
) -> Verdict:
    """Reconcile verified service loss without guessing an application outcome.

    Returns
    -------
    Verdict
        The service verdict or uncertainty during a pending claim.
    """
    verdict = current.classify(seen)
    job = current.attempt.job
    if verdict is Verdict.LIVE and recover(store, job).state is not State.RUNNING:
        return Verdict.UNKNOWN
    if not current.invocation or not seen:
        return verdict
    if _service_gone(current, seen):
        _interrupt_current(store, current)
    return verdict
