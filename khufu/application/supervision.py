"""One detached dispatch per committed receipt, with read-only recovery."""

import dataclasses as dc
import re
import typing as typ

from khufu.application.jobs import recover
from khufu.application.lifecycle import interrupt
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
        state = State.CANCELLED if store.cancelling(attempt.job) else State.RUNNING
        store.record(attempt.job, transition(run, state).state, None)
        store.save_worker(Worker(attempt, identity))
    return state is State.RUNNING


def _owns_stop(current: Worker, attempt: Attempt, identity: str) -> bool:
    """Match the stopping process to the attempt before recording its result.

    Returns
    -------
    bool
        Whether a verified invocation identifies this exact attempt.
    """
    return valid_invocation(identity) and (current.attempt, current.invocation) == (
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
        interrupt(store, finished, recover(store, attempt.job))
    return True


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


def _acknowledge(store: WorkerStore, intent: Worker, receipt: Worker) -> None:
    """Preserve any worker claim committed while the manager answered."""
    with store.transaction():
        if store.worker(intent.attempt.job) == intent:
            store.save_worker(receipt)


def _launch_receipt(attempt: Attempt, reply: Start | Accepted) -> Worker | None:
    """Keep local failure, uncertain transport and malformed receipts unconfirmed.

    Returns
    -------
    Worker | None
        Evidence only for explicit denial or a valid invocation.
    """
    if reply is Start.DENIED:
        return Worker(attempt, denied=True)
    if isinstance(reply, Accepted) and valid_invocation(reply.invocation):
        return Worker(attempt, reply.invocation)
    return None


def _dispatch(store: WorkerStore, host: Supervisor, attempt: Attempt) -> bool:
    """Commit launch intent and the first authoritative response separately.

    Returns
    -------
    bool
        False if cancellation prevented reservation.
    """
    intent = Worker(attempt)
    if not _reserve_worker(store, attempt):
        return False
    receipt = _launch_receipt(attempt, host.start(attempt))
    if receipt is not None:
        _acknowledge(store, intent, receipt)
    return True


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
    if receipt.created and not _dispatch(store, host, Attempt(job)):
        return Verdict.UNKNOWN
    current = store.worker(job)
    if not current:
        return _inspect_unclaimed(store, host, Attempt(job))
    # A claim changes the job state but can leave the worker row identical.
    prior = recover(store, job).state
    seen = host.inspect(current.attempt)
    return _reconcile(store, current, prior, seen)


def _inspect_unclaimed(
    store: WorkerStore, host: Supervisor, attempt: Attempt
) -> Verdict:
    """Inspect an intent gap without starting or adopting a service.

    Returns
    -------
    Verdict
        Unknown when a receipt raced the manager read. Without an invocation,
        a matching service name can establish presence only.
    """
    observed = host.inspect(attempt)
    with store.transaction():
        if store.worker(attempt.job) is not None:
            return Verdict.UNKNOWN
        return Worker(attempt).classify(observed)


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
            interrupt(store, current, run)
    return verdict
