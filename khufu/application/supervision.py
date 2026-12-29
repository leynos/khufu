"""One detached dispatch per committed receipt, with read-only recovery."""

import dataclasses as dc
import re
import typing as typ

from khufu.application.jobs import recover
from khufu.application.lifecycle import fail_start, interrupt
from khufu.application.submission import submit
from khufu.application.worker_diagnostics import Reason, report
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import State
from khufu.domain.submission import Manager, Mode, Receipt, Refusal, Session, Status
from khufu.domain.supervision import (
    Accepted,
    Attempt,
    Load,
    Start,
    Verdict,
    Worker,
    valid_invocation,
)

if typ.TYPE_CHECKING:
    from khufu.domain.jobs import Run
    from khufu.domain.submission import Request
    from khufu.domain.supervision import Observation, Stop
    from khufu.ports.diagnostics import DiagnosticSink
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


@dc.dataclass(frozen=True, slots=True)
class Supervision:
    """Bind private observation to one caller without configuring global output."""

    sink: DiagnosticSink | None = None

    def finalize(
        self,
        store: WorkerStore,
        attempt: Attempt,
        identity: str,
        stop: Stop,
    ) -> bool:
        """Record the first verified event, for example finalize(db, task, uid, stop).

        Returns
        -------
        bool
            True for the original event and exact replays only.
        """
        issue = _record(store, attempt, identity, stop)
        if issue is not None:
            report(self.sink, attempt, issue)
        return issue is None

    def supervise(
        self,
        store: WorkerStore,
        host: Supervisor,
        request: Request,
        expected: Manager,
    ) -> Verdict | Refusal:
        """Dispatch only fresh receipts, for example supervise(db, host, req, owner).

        Returns
        -------
        Verdict | Refusal
            Classified observation or pre-dispatch failure.
        """
        response = self.supervise_with_receipt(store, host, request, expected)
        return response if isinstance(response, Refusal) else response[1]

    def supervise_with_receipt(
        self,
        store: WorkerStore,
        host: Supervisor,
        request: Request,
        expected: Manager,
    ) -> tuple[Receipt, Verdict] | Refusal:
        """Preserve admission during replay, even when the manager is absent.

        Returns
        -------
        tuple[Receipt, Verdict] | Refusal
            For example, an admitted foreground replay has an unknown verdict.
        """
        observed = host.probe(request.plan.environment)
        receipt = submit(store, request, expected, observed)
        if isinstance(receipt, Refusal):
            return receipt
        if store.execution_mode(receipt.job.job) is not Mode.SUPERVISED:
            return receipt, Verdict.UNKNOWN
        return receipt, self._observe_receipt(store, host, receipt, observed)

    def _observe_receipt(
        self,
        store: WorkerStore,
        host: Supervisor,
        receipt: Receipt,
        observed: Manager | Session | None,
    ) -> Verdict:
        """Recover local evidence independently of manager availability.

        Returns
        -------
        Verdict
            Unknown when the service cannot be inspected.
        """
        job = receipt.job.job
        reachable = _reachable(observed)
        should_dispatch = receipt.created and reachable
        if should_dispatch and not _dispatch(store, host, Attempt(job), self.sink):
            return _observed(self.sink, Attempt(job), Verdict.UNKNOWN)
        current = store.worker(job)
        attempt = current.attempt if current else Attempt(job)
        if not receipt.created and store.local_refusal(attempt) is not None:
            report(self.sink, attempt, Reason.LOCAL_ARGUMENT)
        if not reachable:
            return Verdict.UNKNOWN
        verdict = _inspect(store, host, attempt, current)
        return _observed(self.sink, attempt, verdict)


def _reachable(observed: Manager | Session | None) -> bool:
    """Check that the supervisor can contact the manager.

    Returns
    -------
    bool
        True only for positive manager evidence.
    """
    return isinstance(observed, Manager) or (
        isinstance(observed, Session) and observed.status is Status.REACHABLE
    )


def _observed(
    sink: DiagnosticSink | None, attempt: Attempt, verdict: Verdict | None
) -> Verdict:
    """Expose a stable verdict after the writer releases its lock.

    Returns
    -------
    Verdict
        Unknown when a later commit invalidated the inspection.
    """
    if verdict is None:
        report(sink, attempt, Reason.STALE_INSPECTION)
        return Verdict.UNKNOWN
    if verdict in {Verdict.UNKNOWN, Verdict.ORPHAN}:
        report(sink, attempt, Reason[verdict.name])
    return verdict


finalize = Supervision().finalize
supervise = Supervision().supervise
supervise_with_receipt = Supervision().supervise_with_receipt


def _record(
    store: WorkerStore, attempt: Attempt, identity: str, stop: Stop
) -> Reason | None:
    """Verify ownership and serialize stop events.

    Returns
    -------
    Reason | None
        A rejection to publish after the transaction, or no issue.
    """
    if not re.fullmatch(r"[a-f0-9]{32}", stop.event or ""):
        return Reason.FINALIZER_REJECTED
    with store.transaction():
        current = store.worker(attempt.job)
        if not current or current.attempt != attempt:
            return Reason.FINALIZER_STALE
        return _bind_stop(store, current, identity, stop)


def _bind_stop(
    store: WorkerStore, current: Worker, identity: str, stop: Stop
) -> Reason | None:
    """Bind the first stop to a matching invocation inside the writer.

    Returns
    -------
    Reason | None
        A mismatch reason or None for a new event or exact replay.
    """
    if not valid_invocation(identity) or current.invocation != identity:
        return Reason.IDENTITY_MISMATCH
    if current.stop is not None:
        return None if current.stop == stop else Reason.FINALIZER_REJECTED
    finished = dc.replace(current, stop=stop)
    store.save_worker(finished)
    interrupt(store, finished, recover(store, current.attempt.job))
    return None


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


def _dispatch(
    store: WorkerStore, host: Supervisor, attempt: Attempt, sink: DiagnosticSink | None
) -> bool:
    """Commit launch intent and the first authoritative response separately.

    Returns
    -------
    bool
        False if cancellation prevented reservation.
    """
    intent = Worker(attempt)
    if not _reserve_worker(store, attempt):
        return False
    reply = host.start(attempt)
    if reply is Start.INVALID:
        _reject_local(store, intent)
        report(sink, attempt, Reason.LOCAL_ARGUMENT)
        return True
    receipt = _launch_receipt(attempt, reply, sink)
    if receipt is not None:
        _acknowledge(store, intent, receipt)
    return True


def _launch_receipt(
    attempt: Attempt, reply: Start | Accepted, sink: DiagnosticSink | None
) -> Worker | None:
    """Translate a transport result into durable evidence.

    Returns
    -------
    Worker | None
        Only definite denial or a validated receipt can replace the intent.
    """
    if isinstance(reply, Accepted) and not valid_invocation(reply.invocation):
        reply = Start.INVALID_RECEIPT
    if isinstance(reply, Start):
        report(sink, attempt, Reason[reply.value])
        if reply is not Start.DENIED:
            return None
        return Worker(attempt, denied=True)
    return Worker(attempt, reply.invocation)


def _inspect(
    store: WorkerStore, host: Supervisor, attempt: Attempt, current: Worker | None
) -> Verdict | None:
    """Inspect without holding a writer reservation.

    Returns
    -------
    Verdict | None
        None if another writer invalidated this observation.
    """
    if not current:
        return _unreserved(store, host, attempt)
    job = attempt.job
    # A claim changes the job state but can leave the worker row identical.
    prior = recover(store, job).state
    seen = host.inspect(current.attempt)
    return _reconcile(store, current, prior, seen)


def _unreserved(
    store: WorkerStore, host: Supervisor, attempt: Attempt
) -> Verdict | None:
    """Observe a job lacking a persisted worker intent.

    Returns
    -------
    Verdict | None
        The unowned observation, or None after a concurrent dispatch.
    """
    job = attempt.job
    # Without a persisted intent, a name is a search key only. An
    # invocation-free worker can classify presence but never prove ownership.
    observed = host.inspect(attempt)
    with store.transaction():
        if store.worker(job) is not None:
            return None
        return Worker(attempt).classify(observed)


def _reject_local(store: WorkerStore, intent: Worker) -> None:
    """Fail only an untouched reservation when no manager call was possible."""
    job = intent.attempt.job
    with store.transaction():
        run = recover(store, job)
        if run.state is State.QUEUED and store.reserve_local_refusal(intent.attempt):
            fail_start(store, intent, run)


def _reconcile(
    store: WorkerStore, current: Worker, prior: State, seen: Observation | None
) -> Verdict | None:
    """Apply manager evidence only to the same worker and job state.

    Returns
    -------
    Verdict | None
        The service verdict or None when the observation became stale.
    """
    job = current.attempt.job
    with store.transaction():
        run = recover(store, job)
        if store.worker(job) != current or run.state is not prior:
            return None
        # A receipt may have arrived while the manager read was in flight.
        if _failed_without_launch(run, current, seen):
            return Verdict.STOPPED
        verdict = current.classify(seen)
        if verdict is Verdict.LIVE and run.state is not State.RUNNING:
            return Verdict.UNKNOWN
        if current.confirmed_loss(seen):
            interrupt(store, current, run)
    return verdict


def _failed_without_launch(run: Run, current: Worker, seen: Observation | None) -> bool:
    """Recognize terminal failure without inferring the cause or unit ownership.

    Returns
    -------
    bool
        True only with confirmed absence and the unchanged intent.
    """
    return (
        run.state is State.FAILED
        and current == Worker(current.attempt)
        and seen is not None
        and seen.load is Load.ABSENT
    )
