"""One detached dispatch per committed receipt, with read-only recovery."""

import dataclasses as dc
import re
import typing as typ

from khufu.application.jobs import recover
from khufu.application.lifecycle import unresolved
from khufu.application.submission import submit
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import State
from khufu.domain.submission import Refusal
from khufu.domain.supervision import Accepted, Attempt, Start, Verdict, Worker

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
    if not seen or (seen.active, seen.result) != ("active", "success"):
        return False
    if not seen.matches(identity):
        return False
    with store.transaction():
        if store.worker(attempt.job) != Worker(attempt, identity):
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
    if not re.fullmatch(r"[a-f0-9]{32}", stop.event or ""):
        return False
    with store.transaction():
        current = store.worker(attempt.job)
        if not current or current.attempt != attempt:
            return False
        if not identity or current.invocation != identity:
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
        if isinstance(reply, Accepted):
            with store.transaction():
                if store.worker(job) == Worker(attempt):
                    store.save_worker(Worker(attempt, reply.invocation))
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
    gone = seen.load == "not-found"
    inactive = seen.matches(current.invocation) and seen.active in {
        "inactive",
        "failed",
    }
    if any((gone, inactive, current.stop)):
        with store.transaction():
            if store.worker(job) == current:
                _interrupt(store, current)
    return verdict
