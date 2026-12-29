"""Coordinate execution and observation against existing durable job history.

Only the worker holds the mutation lock. It rechecks its durable identity
after waiting and keeps the lock throughout the effect.
"""

import contextlib
import dataclasses as dc
import math
import time
import typing as typ

from khufu.application import image_diagnostics
from khufu.application.jobs import record_change, recover
from khufu.domain.job_transitions import transition
from khufu.domain.jobs import Effect, Phase, Result, State, TransitionError
from khufu.domain.ledger import Job
from khufu.domain.supervision import Outcome, valid_invocation

if typ.TYPE_CHECKING:
    import collections.abc as cabc

    from khufu.domain import jobs, supervision
    from khufu.domain.image_receipts import ImageReceipt
    from khufu.domain.ledger import Digest
    from khufu.ports.ledger import LedgerReader
    from khufu.ports.mutation_lock import MutationLocks
    from khufu.ports.supervision import ControlStore


@dc.dataclass(frozen=True, slots=True)
class Clock:
    """Supply one monotonic time base for waiting and sleeping."""

    monotonic: cabc.Callable[[], float] = time.monotonic
    sleep: cabc.Callable[[float], None] = time.sleep


SYSTEM_CLOCK = Clock()


def observe(
    store: LedgerReader,
    job: Digest,
    *,
    wait: float | None = None,
    clock: Clock = SYSTEM_CLOCK,
) -> State | None:
    """Observe without changing the job, for example observe(store, job, wait=2).

    Returns
    -------
    State | None
        Current state for plain reads, or a settled state on a timed wait.
        None indicates only expiration of the observer's deadline.

    Raises
    ------
    ValueError
        If the caller supplies an invalid observation period.
    """
    if wait is None:
        return recover(store, job).state
    if not math.isfinite(wait) or wait < 0:
        message = "invalid observer timeout"
        raise ValueError(message)
    return _wait(store, job, clock.monotonic() + wait, clock)


def _wait(
    store: LedgerReader, job: Digest, deadline: float, clock: Clock
) -> State | None:
    """Poll a valid monotonic deadline without taking a writer reservation.

    Returns
    -------
    State | None
        The first settled state or None when the observer expires.
    """
    while True:
        state = recover(store, job).state
        if state not in {State.QUEUED, State.RUNNING, State.RECONCILING}:
            return state
        remaining = deadline - clock.monotonic()
        if remaining <= 0:
            return None
        clock.sleep(min(remaining, 0.1))


def _running_job(store: ControlStore, identity: Digest) -> Job:
    """Load an authorized job inside the mutation transaction.

    Returns
    -------
    Job
        The current job, for example _running_job(store, owner.attempt.job).

    Raises
    ------
    TransitionError
        If the job disappeared or left the running state.
    """
    job = store.lookup(Job, identity)
    if job is None or recover(store, identity).state is not State.RUNNING:
        raise TransitionError
    return job


def _verified(store: ControlStore, owner: supervision.Worker) -> Job:
    """Check the durable attempt, for example _verified(store, worker).

    Returns
    -------
    Job
        Persisted job including the authenticated environment.

    Raises
    ------
    TransitionError
        If a stale or unverified caller tries to run an effect.
    """
    identity = owner.attempt.job
    with store.transaction():
        if not valid_invocation(owner.invocation) or store.worker(identity) != owner:
            raise TransitionError
        if store.cancelling(identity):
            raise TransitionError
        return _running_job(store, identity)


@contextlib.contextmanager
def mutation(
    store: ControlStore,
    locks: MutationLocks,
    owner: supervision.Worker,
    *,
    timeout: float,
) -> cabc.Generator[Job]:
    """Protect an effect window, for example mutation(db, locks, owner, timeout=1).

    Yields
    ------
    Job
        The verified job while the worker holds its exclusive lock.

    Raises
    ------
    TransitionError
        If the job changed while waiting for the lock.
    """
    if owner.stop or owner.denied:
        raise TransitionError
    job = _verified(store, owner)
    with locks.hold(job.environment, timeout):
        if _verified(store, owner) != job:
            raise TransitionError
        yield job


@dc.dataclass(frozen=True, slots=True)
class Observers:
    """Bind service and optional typed effect checks at the composition root."""

    inspect: (
        cabc.Callable[[supervision.Attempt], supervision.Observation | None] | None
    ) = None
    observe: cabc.Callable[[jobs.Intent], jobs.Observation | None] | None = None
    image: cabc.Callable[[ImageReceipt], ImageReceipt | None] | None = None
    sink: image_diagnostics.DiagnosticSink | None = None

    def gone(self, owner: supervision.Worker) -> bool:
        """Check for verified loss outside the writer transaction.

        Returns
        -------
        bool
            Whether this service can no longer run effects.
        """
        if owner.stop or owner.denied:
            return settled(owner)
        seen = self.inspect(owner.attempt) if self.inspect else None
        if seen is None:
            return False
        return owner.confirmed_loss(seen)

    def effect(self, intent: jobs.Intent) -> jobs.Observation | None:
        """Check the observation against the exact pending attempt.

        Returns
        -------
        jobs.Observation | None
            Typed evidence, if this operation has an available observer.

        Raises
        ------
        TransitionError
            When an observer returns another attempt's evidence.
        """
        change = self.observe(intent) if self.observe else None
        if change is None:
            return None
        if (change.step, change.attempt) != (intent.step, intent.attempt):
            raise TransitionError
        return change


def settled(owner: supervision.Worker) -> bool:
    """Check durable terminal evidence, for example settled(claimed).

    Returns
    -------
    bool
        True for explicit denial or a stop with a verified invocation.
    """
    return owner.denied or (
        owner.stop is not None and valid_invocation(owner.invocation)
    )


def _failed(run: jobs.Run) -> bool:
    """Check only the latest outcome of each step, excluding superseded failures.

    Returns
    -------
    bool
        Whether a current step failed definitively.
    """
    latest = {item.intent.step: item.outcome for item in run.attempts}
    return any(item and item.result is Result.FAILURE for item in latest.values())


def _outcome(run: jobs.Run, owner: supervision.Worker | None) -> State:
    """Choose a safe terminal result when no executor can continue the job.

    Returns
    -------
    State
        Failed for definitive failure, otherwise indeterminate.
    """
    if any(item.phase is Phase.NEEDS_RECONCILIATION for item in run.attempts):
        return State.INDETERMINATE
    stop = owner.stop if owner else None
    if stop and stop.result in {Outcome.SIGNAL, Outcome.EXIT_CODE, Outcome.TIMEOUT}:
        return State.FAILED
    return State.FAILED if _failed(run) else State.INDETERMINATE


def reconcile(
    store: ControlStore,
    job: Digest,
    owner: supervision.Worker | None,
    observers: Observers,
) -> State:
    """Observe uncertain attempts, for example reconcile(db, job, owner, checks).

    Returns
    -------
    State
        The persisted result. A missing observer leaves the effect uncertain.
    """
    run = recover(store, job)
    changes, pending = _observations(store, job, run, observers)
    with store.transaction():
        current = recover(store, job)
        if current != run or store.worker(job) != owner:
            return current.state
        state = _settle(store, job, owner, _record_outcomes(store, job, run, changes))
    image_diagnostics.recovered(observers.sink, owner, state, pending=pending)
    return state


type _Evidence = tuple[jobs.Observation, ImageReceipt | None]


def _observations(
    store: ControlStore, job: Digest, run: jobs.Run, observers: Observers
) -> tuple[list[_Evidence], bool]:
    """Collect typed observations without holding a SQLite writer reservation.

    Returns
    -------
    tuple[list[_Evidence], bool]
        Ordered evidence and whether an image still lacks an observation.
    """
    changes: list[_Evidence] = []
    pending = False
    for attempt in run.attempts:
        if attempt.phase is not Phase.NEEDS_RECONCILIATION:
            continue
        intent = attempt.intent
        prior = _pending_image(store, job, intent)
        if prior is not None and _history_changed(store, job, run):
            return [], False
        if evidence := _evidence(observers, intent, prior):
            changes.append(evidence)
        elif prior is not None:
            pending = True
    return changes, pending


def _history_changed(store: ControlStore, job: Digest, run: jobs.Run) -> bool:
    """Check that the receipt read belongs to the observed history.

    Returns
    -------
    bool
        True when another writer changed the run during observation.
    """
    return recover(store, job) != run


def _pending_image(
    store: ControlStore, job: Digest, intent: jobs.Intent
) -> ImageReceipt | None:
    """Distinguish image reservations from legacy builds and unrelated effects.

    Returns
    -------
    ImageReceipt | None
        The coherent receipt for this attempt when one exists.
    """
    if intent.effect is not Effect.BUILD:
        return None
    return store.image_receipt(job, intent.step, intent.attempt)


def _evidence(
    observers: Observers, intent: jobs.Intent, prior: ImageReceipt | None
) -> _Evidence | None:
    """Derive image outcomes from receipts because a digest cannot recover an ID.

    Returns
    -------
    _Evidence | None
        One verified pair or no authoritative observation.
    """
    if prior is None:
        change = observers.effect(intent)
        return (change, None) if change else None
    result = observers.image(prior) if observers.image else None
    if result is None:
        return None
    return _confirmed(intent, prior, result)


def _confirmed(
    intent: jobs.Intent, prior: ImageReceipt, result: ImageReceipt
) -> _Evidence:
    """Bind the recovered identity to the original immutable reservation.

    Returns
    -------
    _Evidence
        A terminal receipt and its corresponding history event.

    Raises
    ------
    TransitionError
        If the image observer substitutes another build or a nonterminal phase.
    """
    outcome = result.observation(intent.step)
    if not outcome or not result.follows(prior):
        raise TransitionError
    return outcome, result


def _record_outcomes(
    store: ControlStore, job: Digest, run: jobs.Run, changes: list[_Evidence]
) -> jobs.Run:
    """Stop recording evidence at the first terminal transition.

    Returns
    -------
    jobs.Run
        The projection after the accepted observations.
    """
    for change, receipt in changes:
        run = record_change(store, job, run, change)
        if receipt is not None:
            store.save_image(job, change.step, receipt)
        if run.state is State.INDETERMINATE:
            break
    return run


def _settle(
    store: ControlStore, job: Digest, owner: supervision.Worker | None, run: jobs.Run
) -> State:
    """Record the final decision in the same reservation as the evidence.

    Returns
    -------
    State
        The outcome obtained from the transition relation.
    """
    if run.state is State.INDETERMINATE:
        return run.state
    target = transition(run, _outcome(run, owner)).state
    store.record(job, target, None)
    return target
