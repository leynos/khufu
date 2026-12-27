"""One detached dispatch per committed receipt, with read-only recovery."""

import dataclasses as dc
import typing as typ

from khufu.application.jobs import recover
from khufu.application.submission import submit
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import State
from khufu.domain.submission import Refusal
from khufu.domain.supervision import Attempt, Start, Verdict, Worker

if typ.TYPE_CHECKING:
    from khufu.domain.submission import Manager, Request
    from khufu.domain.supervision import Observation, Stop
    from khufu.ports.supervision import Supervisor, WorkerStore


def claim(
    store: WorkerStore, attempt: Attempt, identity: str, seen: Observation | None
) -> bool:
    """Bind the worker once before effects, for example claim(db, task, uid, seen).

    Returns
    -------
    bool
        True only for the process winning this invocation.
    """
    if not seen or seen.active != "active":
        return False
    if not seen.matches(identity):
        return False
    with store.transaction():
        if store.worker(attempt.job) != Worker(attempt):
            return False
        run = recover(store, attempt.job)
        if run.state is not State.QUEUED:
            return False
        if store.cancelling(attempt.job):
            store.record(attempt.job, transition(run, State.CANCELLED).state, None)
            store.save_worker(Worker(attempt, identity))
            return False
        store.record(attempt.job, transition(run, State.RUNNING).state, None)
        store.save_worker(Worker(attempt, identity))
    return True


def finalize(store: WorkerStore, attempt: Attempt, identity: str, stop: Stop) -> bool:
    """Record the first verified event, for example finalize(db, task, uid, stop).

    Returns
    -------
    bool
        True for the original event and exact replays only.
    """
    with store.transaction():
        current = store.worker(attempt.job)
        if not current or current.attempt != attempt:
            return False
        if not identity or current.invocation != identity:
            return False
        if current.stop is not None:
            return current.stop == stop
        store.save_worker(dc.replace(current, stop=stop))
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


def supervise(
    store: WorkerStore, host: Supervisor, request: Request, expected: Manager
) -> Verdict | Refusal:
    """Dispatch only fresh receipts, for example supervise(db, host, req, owner).

    Returns
    -------
    Verdict | Refusal
        Classified observation or pre-dispatch failure.
    """
    receipt = submit(store, request, expected, host.probe(request.plan.environment))
    if isinstance(receipt, Refusal):
        return receipt
    job = receipt.job.job
    attempt = Attempt(job)
    reply = Start.UNCERTAIN
    if receipt.created:
        with store.transaction():
            if recover(store, job).state is not State.QUEUED:
                return Verdict.UNKNOWN
            store.save_worker(Worker(attempt))
        reply = host.start(attempt)
    seen = host.inspect(attempt)
    if reply is Start.DENIED and getattr(seen, "load", None) == "not-found":
        _deny(store, attempt)
    current = store.worker(job)
    if not current:
        return Verdict.UNKNOWN
    if reply is Start.ACCEPTED and not current.invocation:
        return Verdict.UNKNOWN
    return current.classify(seen)
