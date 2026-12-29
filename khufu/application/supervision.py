"""One detached dispatch per committed receipt, with read-only recovery."""

import dataclasses as dc
import re
import typing as typ

from khufu.application.jobs import recover
from khufu.application.submission import submit
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import State
from khufu.domain.submission import Refusal
from khufu.domain.supervision import (
    Accepted,
    Attempt,
    Start,
    Verdict,
    Worker,
    valid_invocation,
)

if typ.TYPE_CHECKING:
    from khufu.domain.jobs import Run
    from khufu.domain.submission import Manager, Request
    from khufu.domain.supervision import Observation, Stop
    from khufu.ports.supervision import Supervisor, WorkerStore


def claim(
    store: WorkerStore, attempt: Attempt, identity: str, seen: Observation | None
) -> bool:
    """Bind the worker once before effects, for example claim(db, task, uid, seen).

    The caller obtains the manager snapshot outside the writer transaction.
    Recheck the stored attempt, invocation and queued state inside the
    transaction so a stale snapshot cannot revive a replaced worker.

    Returns
    -------
    bool
        True only for the process winning this invocation.
    """
    if not seen or not seen.running:
        return False
    if not seen.matches(identity):
        return False
    with store.transaction():
        if store.worker(attempt.job) != Worker(attempt, identity):
            return False
        run = recover(store, attempt.job)
        if run.state is not State.QUEUED:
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
        if not valid_invocation(identity) or current.invocation != identity:
            return False
        if current.stop is not None:
            return current.stop == stop
        store.save_worker(dc.replace(current, stop=stop))
        _interrupt(store, current, recover(store, attempt.job))
    return True


def _dispatch(store: WorkerStore, host: Supervisor, attempt: Attempt) -> None:
    """Commit launch intent and the first authoritative response separately."""
    intent = Worker(attempt)
    with store.transaction():
        store.save_worker(intent)
    reply = host.start(attempt)
    if reply is Start.UNCERTAIN or reply is Start.INVALID:
        return
    if isinstance(reply, Accepted) and not valid_invocation(reply.invocation):
        return
    receipt = (
        Worker(attempt, reply.invocation)
        if isinstance(reply, Accepted)
        else Worker(attempt, denied=True)
    )
    with store.transaction():
        if store.worker(attempt.job) == intent:
            store.save_worker(receipt)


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
    if receipt.created:
        _dispatch(store, host, Attempt(job))
    current = store.worker(job)
    if not current:
        # Without a persisted intent, a name is a search key only. An
        # invocation-free worker can classify presence but never prove ownership.
        attempt = Attempt(job)
        observed = host.inspect(attempt)
        with store.transaction():
            if store.worker(job) is not None:
                return Verdict.UNKNOWN
            return Worker(attempt).classify(observed)
    # A claim changes the job state but can leave the worker row identical.
    prior = recover(store, job).state
    seen = host.inspect(current.attempt)
    return _reconcile(store, current, prior, seen)


def _interrupt(store: WorkerStore, current: Worker, run: Run) -> None:
    """Preserve unresolved effects, for example _interrupt(db, owner, run)."""
    job = current.attempt.job
    if current.denied and run.state is State.QUEUED:
        for target in (State.INTERRUPTED, State.RECONCILING, State.FAILED):
            run = transition(run, target)
            store.record(job, target, None)
    elif run.state in {State.QUEUED, State.RUNNING}:
        store.record(job, transition(run, State.INTERRUPTED).state, None)


def _reconcile(
    store: WorkerStore, current: Worker, prior: State, seen: Observation | None
) -> Verdict:
    """Apply manager evidence only to the same worker and job state.

    Returns
    -------
    Verdict
        The service verdict or uncertainty when the observation became stale.
    """
    job = current.attempt.job
    with store.transaction():
        run = recover(store, job)
        if store.worker(job) != current or run.state is not prior:
            return Verdict.UNKNOWN
        # A receipt may have arrived while the manager read was in flight.
        verdict = current.classify(seen)
        if verdict is Verdict.LIVE and run.state is not State.RUNNING:
            return Verdict.UNKNOWN
        if current.confirmed_loss(seen):
            _interrupt(store, current, run)
    return verdict
